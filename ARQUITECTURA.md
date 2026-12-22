# Arquitectura e instalación — Triage AI

Detalle técnico del sistema (arquitectura, instalación y uso). Resumen y resultados en el [README](README.md).

---

## 1. Arquitectura y detalle por componente

### 1.1 Flujo del sistema

```mermaid
flowchart TD
    IN["derivaciones.csv (texto libre + edad_rango)"] --> IO["1. Carga CSV (pipeline/csv_io.py -> ReferralRecord)"]
    IO --> ANON_IN["2. Privacidad de entrada (privacy/anonymizer.py -> RegexAnonymizer)"]
    ANON_IN --> ROUTER["3a. Enrutador de resiliencia (providers/router.py -> ProviderRouter)"]
    ROUTER -->|"Primario local"| OLLAMA["OllamaProvider (qwen3.5:4b + JSON Schema)"]
    ROUTER -->|"Caída o timeout (CA4)"| RULES["KeywordRuleClassifier (prefijo [Respaldo])"]
    OLLAMA --> GUARD["3b. Guardrails clínicos y de salida (safety/clinical_guard.py -> ClinicalSafetyGuard)"]
    RULES --> GUARD
    GUARD --> OUT_CSV["4a. salida.csv (5 columnas estrictas)"]
    GUARD --> OUT_AUDIT["4b. audit.json (--audit-out opcional)"]
```

### 1.2 Decisiones tomadas por componente

1. **Reglas y formatos base (`triage_ai/domain/`):**
   - *Qué hace:* Define qué datos entran y qué forma exacta debe tener una respuesta válida del sistema: solo permite las **6 especialidades de la lista cerrada**, los **4 niveles de urgencia**, una explicación breve y una confianza numérica entre `0` y `1`.
   - *Por qué se hizo así:* Actúa como un molde único que obliga tanto a la IA como a la regla de respaldo a responder con la misma estructura (y si el modelo entrega la confianza como porcentaje, p. ej. `95`, la corrige automáticamente a `0.95`). Además, mantiene las reglas del negocio separadas de Ollama y del CSV, para que cambiar de modelo o de formato de archivo en el futuro no obligue a tocar el resto del sistema.

2. **Filtro de datos personales (`triage_ai/privacy/`):**
   - *Qué hace:* Detecta y reemplaza correos (`[EMAIL]`), RUT (`[RUT]`) y teléfonos (`[TELEFONO]`) en dos momentos: antes de entregarle el texto al modelo y nuevamente sobre la explicación final antes de guardarla.
   - *Por qué se hizo así:* Los RUT ficticios del desafío tienen dígito verificador inválido a propósito, por lo que el filtro busca el formato de RUT sin exigir validación matemática. Tampoco oculta nombres propios, para evitar borrar por accidente términos médicos o nombres de síndromes.

3. **Clasificador con IA local y plan de respaldo (`triage_ai/providers/`):**
   - *Qué hace:* Intenta clasificar cada derivación con el modelo local `qwen3.5:4b` en Ollama. Si Ollama está apagado, supera el tiempo máximo (`60 s`) o devuelve un formato inválido, el sistema **no se detiene ni deja filas en blanco**: activa automáticamente un clasificador secundario sin IA basado en búsqueda de palabras clave clínicas (`KeywordRuleClassifier`).
   - *Qué significa la marca `[Respaldo]`:* Como `salida.csv` solo permite 5 columnas fijas (no se puede agregar una columna extra para avisar que falló la IA), cuando actúa esta regla de emergencia el sistema **escribe el prefijo `[Respaldo]` al comienzo de la columna `explicacion`** (p. ej.: `"[Respaldo] Regla por palabras clave: se menciona 'dolor de pecho' en la derivación."`) y registra `"provider_used": "rules"` en `audit.json`. Así quien revisa la planilla distingue de inmediato qué propuestas hizo la IA y cuáles resolvió la regla de contingencia.
   - *Por qué se hizo así:* Operar 100 % en local protege la privacidad clínica y tiene costo `$0`, mientras que el respaldo garantiza continuidad operativa ante caídas del servicio (R6 / CA4). Las instrucciones al modelo se escribieron usando solo `guia_urgencia.md` (sin mirar `etiquetas.csv`), y se apagó el razonamiento largo (`think=False`) porque agotaba el límite interno de respuesta y provocaba demoras o salidas vacías.

4. **Red de seguridad clínica y `Revisión humana` (`triage_ai/safety/`):**
   - *Qué hace:* Revisa cada predicción antes de exportarla para frenar errores clínicos riesgosos, asegurar que la explicación no pase de 30 palabras (citando siempre algún dato real del texto) y enviar casos dudosos a `Revisión humana`.
   - *Cuándo envía a `Revisión humana` (3 situaciones):*
     1. El texto menciona un signo de alarma real —distinguiendo negaciones para que frases como *"sin dolor de pecho"* no activen falsas alarmas— pero el clasificador propuso `Regular`.
     2. El clasificador reporta una confianza baja (menor a `0.70`), dejando escrito el motivo para el médico revisor.
     3. El propio modelo marca `Revisión humana` ante un texto contradictorio o insuficiente.
   - *Por qué dio `0.0 %` en `Revisión humana`:* En las 120 derivaciones, `qwen3.5:4b` identificó bien los cuadros graves (ninguno quedó como `Regular`) y mostró una tendencia habitual en modelos de lenguaje pequeños a sobreestimar su seguridad (asignó confianzas altas, entre `0.92` y `0.98`, incluso en textos vagos). Se decidió mantener esta red activa como freno de emergencia (especialmente valioso si entra el modo `[Respaldo]`), sin forzar reglas artificiales que recargaran al médico revisor con falsas alarmas.

5. **Lectura de archivos y registro de auditoría (`triage_ai/pipeline/`):**
   - *Qué hace:* Lee el CSV de entrada, pasa cada fila por las etapas anteriores y guarda los resultados.
   - *Por qué se hizo así:* Mantiene `salida.csv` estrictamente con las 5 columnas pedidas para no romper herramientas de corrección automática, y guarda por separado en `audit.json` los detalles internos (qué motor respondió, cuántos datos personales se ocultaron, tokens consumidos y si actuó la red de seguridad).

6. **Evaluador de desempeño clínico (`triage_ai/evaluation/`):**
   - *Qué hace:* Compara las predicciones contra las 40 derivaciones con respuesta oficial, generando métricas, matrices de confusión y el listado de errores.
   - *Por qué se eligieron estas métricas:* En triage clínico equivocarse no cuesta lo mismo en todas las direcciones: dejar un caso **Urgente** como **Regular** pone en riesgo al paciente, mientras que enviarlo a **Revisión humana** es seguro. Por eso priorizamos tener **`0` errores críticos (`Urgente -> Regular`)** y medir cuántas urgencias quedan cubiertas de forma segura, complementándolo con *Precision (Macro)*, *Recall (Macro)* y *Macro-F1* para evaluar el desempeño equilibrado en todas las especialidades y niveles.

---

## 2. Instalación y configuración

### 2.1 Instalar Ollama y descargar el modelo

Instala el servidor local de Ollama y descarga el modelo `qwen3.5:4b`:

```bash
# Instalar Ollama en Linux (detecta GPU NVIDIA/CUDA automáticamente)
curl -fsSL https://ollama.com/install.sh | sh

# Descargar el modelo configurado por defecto (~3 GB)
ollama pull qwen3.5:4b

# Verificar que el modelo responda (y con `ollama ps` confirmar uso de GPU/CPU)
ollama run qwen3.5:4b "Responde solo OK"
ollama ps
```

### 2.2 Construir el ambiente de trabajo en Python

Requiere Python `>= 3.11`:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

### 2.3 Variables de configuración (`.env`)

`.env.example` y `triage_ai/config.py` mantienen los mismos valores por defecto:

| Variable | Por defecto | Propósito |
| :--- | :--- | :--- |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Endpoint del servidor local de Ollama. |
| `OLLAMA_MODEL` | `qwen3.5:4b` | Modelo local utilizado para clasificación estructurada. |
| `LLM_TIMEOUT_SECONDS` | `60` | Tiempo máximo de espera por derivación antes de activar `[Respaldo]`. |
| `CONFIDENCE_THRESHOLD` | `0.70` | Umbral bajo el cual la derivación se escala a `Revisión humana`. |

---

## 3. Cómo usar el sistema

Activa siempre el entorno virtual antes de usar la CLI:

```bash
source .venv/bin/activate
```

### 3.1 Clasificar derivaciones (`triage-ai run`)

```bash
# Modo por defecto (auto): usa Ollama local y cae a regla simple [Respaldo] si Ollama falla
triage-ai run --input problema-6/06_derivaciones/derivaciones.csv --output salida.csv --provider auto --audit-out audit.json

# Ejecutar explícitamente con Ollama (conserva respaldo [Respaldo] ante caídas/timeouts)
triage-ai run --input problema-6/06_derivaciones/derivaciones.csv --output salida.csv --provider ollama --audit-out audit.json

# Ejecutar solo la regla base de palabras clave (instantáneo, sin Ollama)
triage-ai run --input problema-6/06_derivaciones/derivaciones.csv --output salida.csv --provider rules
```

- **`salida.csv`** cumple estrictamente las 5 columnas oficiales: `derivacion_id,especialidad,urgencia,explicacion,confianza`.
- **`audit.json`** (`--audit-out`, opcional) guarda la trazabilidad sin contaminar `salida.csv`: proveedor efectivo (`ollama` o `rules`), conteo de PII ocultado, guardrails activados, tokens y costo estimado.

### 3.2 Evaluar resultados (`triage-ai evaluate`)

Compara las predicciones de `salida.csv` contra la regla simple sobre las 40 derivaciones etiquetadas, mostrando métricas clínicas, consumo de tokens, matrices de confusión y detalle de errores:

```bash
triage-ai evaluate --input problema-6/06_derivaciones/derivaciones.csv --labels problema-6/06_derivaciones/etiquetas.csv --predictions salida.csv
```

### 3.3 Ejecutar pruebas y verificación de calidad (100 % offline)

```bash
ruff check .
ruff format --check .
pytest
```
