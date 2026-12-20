# Triage AI — Clasificador y priorizador de derivaciones clínicas

## 1. Decisiones técnicas y uso de IA

1. **Arquitectura elegida y modelo de priorización**
   - Se construyó un flujo modular de 4 etapas en Python que opera **100 % en local** (costo real `$0`, sin enviar textos clínicos a servicios externos):
     - **Etapa 1 — Lectura del CSV:** carga cada derivación (texto libre + rango de edad).
     - **Etapa 2 — Filtro de privacidad:** oculta localmente correos, RUT y teléfonos antes de que el texto llegue al modelo.
     - **Etapa 3 — Clasificación con plan de respaldo:** `qwen3.5:4b` en Ollama propone especialidad, urgencia, explicación y confianza. Si Ollama está apagado, tarda más de `60 s` o responde un formato inválido, el sistema no se detiene: usa una **regla simple de palabras clave (sin IA)** como plan de emergencia. Como `salida.csv` solo admite 5 columnas fijas, esas filas se identifican escribiendo la marca **`[Respaldo]` al inicio de la columna `explicacion`** (p. ej. `"[Respaldo] Regla por palabras clave: se menciona 'dolor de pecho' en la derivación."`) y `"provider_used": "rules"` en `audit.json`. Así, quien revisa sabe qué propuestas hizo la IA y cuáles la regla de contingencia.
     - **Etapa 4 — Red de seguridad y exportación:** revisa cada propuesta (alarmas clínicas, baja confianza, límite de 30 palabras, datos personales) y guarda `salida.csv` más `audit.json` por separado.
   - *Modelo de priorización y supuestos:* se diseñó bajo riesgo clínico asimétrico (dejar un caso `Urgente` como `Regular` es el error crítico a evitar; derivar a `Revisión humana` ante duda es seguro). El prompt usa exclusivamente `guia_urgencia.md` (sin copiar ejemplos de `etiquetas.csv`), asume que una persona siempre toma la decisión final y mantiene los nombres propios sin ocultar para no borrar términos médicos o nombres de síndromes.

2. **Cómo se validaron los casos límite**
    
    La validación se hizo en dos niveles complementarios:
    1. **Nivel 1 — Pruebas automatizadas forzando fallos** (`pytest`, 19 tests en `tests/`): cubren los casos límite de privacidad, caída de Ollama, negaciones, contradicciones y límite de 30 palabras.
    2. **Nivel 2 — Evaluación real con `qwen3.5:4b`** sobre el dataset del desafío: mide el desempeño clínico real del modelo.

   **Nivel 1 — Pruebas automatizadas (`pytest`):**
   - **Privacidad con RUT inválidos (CA2):** un test recorre las **120 filas reales de `derivaciones.csv`**, verifica que se detecten exactamente las **10 filas con datos personales** y comprueba automáticamente que en el texto limpio no sobreviva ningún formato de RUT, ni secuencias numéricas de teléfono; además, otro test inyecta correos/RUT/teléfonos dentro de una explicación simulada del modelo para confirmar que el segundo filtro de salida también los borra.
   - **Caída o lentitud de Ollama (CA4):** se probó ejecutando la CLI real apuntando a un puerto apagado (`http://127.0.0.1:1`) y simulando `TimeoutError` / `ConnectionError`, comprobando que el programa no se cae, completa el CSV con la regla de respaldo (ver Etapa 3 en 1.1) y que **todas** las filas llevan la marca `[Respaldo]`.
   - **Síntomas negados, contradicciones clínicas y límite de 30 palabras (CA1 y CA3):** como `qwen3.5:4b` rara vez falla en todos estos bordes a la vez, se usaron clasificadores simulados (*mocks*) que devuelven errores deliberados —marcar `"vómitos con sangre"` como `Regular`, entregar `confianza = 0.55` o generar textos de >35 palabras sin citar la fuente— verificando que la red de seguridad los escale a `Revisión humana` y recorte a `<= 30` palabras conservando la cita. En paralelo, se pasaron frases con negación (*"sin dolor de pecho"*, *"sin sangrado"*, *"sin ideas de hacerse daño"*) comprobando que el detector devuelva cero falsas alarmas.

   **Nivel 2 — Evaluación real con `qwen3.5:4b`:**
   - **Validación clínica con `etiquetas.csv` y corrida completa (CA1 y CA5):** se separaron primero las **40 derivaciones con respuesta conocida** y se evaluó la salida real de Ollama con `triage-ai evaluate` (matrices de confusión y listado de discrepancias), confirmando **`0` urgentes clasificadas como `Regular` (8/8 detectadas)**; luego se procesaron las **120 derivaciones** revisando `salida_ollama_final.csv` y `audit_ollama_final.json` para confirmar formato de 5 columnas, ocultar las 10 filas con PII y mantener todas las explicaciones bajo 30 palabras.

3. **Qué herramientas de IA usé y qué corregí manualmente:**
   - *Herramientas de IA:* **Ollama (`qwen3.5:4b`)** como clasificador local dentro del producto, y **Antigravity (agente de desarrollo con IA)** como asistente para construir el sistema. Las decisiones de diseño, el criterio clínico y la validación de resultados fueron míos; el agente propuso, implementó y revisó.
   - *Cómo trabajé con Antigravity (de la idea al código):*
     1. **Acotar antes de construir.** Antes de escribir código, usé al agente como interlocutor crítico: le pedí que cuestionara mi plan con preguntas hasta resolver las decisiones abiertas (qué proveedor de IA usar, qué hacer si falla, qué significa "dudoso", qué se considera error grave, qué no entra en el alcance). Cada decisión quedó escrita en un archivo de reglas del proyecto (`AGENTS.md`) como invariantes que el agente debía respetar: listas cerradas de especialidades y urgencias, `salida.csv` de exactamente 5 columnas, umbral de confianza `0.70`, no validar el dígito verificador del RUT, no ocultar nombres propios y no copiar casos de `etiquetas.csv` al prompt ni a las reglas.
     2. **Dividir en tickets pequeños y ordenados.** Con esas decisiones, el trabajo se partió en 7 tickets (carpeta `.scratch/`), cada uno con su criterio de aceptación ligado a `CA1`–`CA5` y con dependencias explícitas (primero contratos y privacidad, luego el flujo con la regla simple, después la red de seguridad, los proveedores de IA, la cascada de respaldo y por último la evaluación y el README). Así cada paso entregaba algo que ya funcionaba de punta a punta antes de sumar el siguiente.
     3. **Implementar con pruebas y poco código.** Pedí al agente avanzar ticket por ticket, escribiendo primero la prueba (que corre sin internet ni Ollama) y luego el código mínimo para pasarla, sin agregar funciones que nadie pidió.
     4. **Revisión cruzada.** Al terminar, el agente revisó el resultado en dos ejes separados: *¿sigue las reglas del proyecto?* y *¿cumple lo que pedía cada ticket?*. Esa revisión detectó fallas reales antes de probar con el modelo: la cita textual se perdía al recortar a 30 palabras, `[Respaldo]` podía aparecer duplicado, y faltaba verificar que el tiempo máximo de espera llegara realmente al cliente.
     5. **Probar en mi equipo y corregir con evidencia.** Ejecuté el sistema con Ollama en mi GPU, y con cada error o resultado extraño volví al agente con el síntoma exacto (mensaje de error, fila, métrica) para diagnosticarlo y corregirlo. Las respuestas del agente las contrasté con los datos antes de aceptarlas (por ejemplo, revisar fila por fila por qué `DER-057` y `DER-059` fallaban en vez de aceptar una explicación genérica).
   - *Qué detecté y corregí a partir de mis pruebas manuales:*
     - **Timeouts y JSON vacío con `qwen3.5:4b`:** en las primeras pruebas locales el modo `thinking` consumía los tokens de salida antes de escribir el JSON; lo corregí ajustando el timeout a `60 s` y dejando `think=False`.
     - **Desvío en el formato de confianza:** el modelo devolvió `confianza: 95` (`0–100`) en vez de `0.95` (`0–1`), lo que rompía la validación; se corrigió normalizando esa escala y precisando la instrucción en el prompt.
     - **Simplificación a una solución 100 % local:** el plan original incluía una API externa (Gemini) como primera opción y Ollama como respaldo; decidí eliminarla y su código asociado para dejar una arquitectura más limpia, privada y sin dependencias en la nube.
     - **Revisión clínica de errores, sobreconfianza y costos:** inspeccioné manualmente las matrices de confusión para explicar por qué el modelo confunde especialidades en textos vagos o de control (`DER-057`, `DER-059`, `DER-106`), detecté que el `0 %` en `Revisión humana` proviene de la sobreconfianza del modelo (`0.92–0.98`), y agregué el conteo de tokens de entrada/salida para estimar el costo equivalente en API comercial (`~$0.012 USD` en las 40 evaluadas; `$0` real en local).
     - **Documentación:** el README lo fui afinando yo con el agente, pidiendo lenguaje menos técnico y explicaciones donde un revisor no entendería (por ejemplo, qué significa `[Respaldo]`).

---

## 2. Resultados medidos y entregables

> **Reporte completo del entregable:** El archivo [`resultados/eval_ollama_train.md`](resultados/eval_ollama_train.md) contiene la **tabla comparativa completa de resultados** (Componente IA vs. Regla simple), las matrices de confusión de ambos motores y el **listado íntegro de ejemplos de error** generados por `triage-ai evaluate` sobre las 40 derivaciones etiquetadas.

### 2.1 Resultados medidos (`qwen3.5:4b` local)

Evaluación reproducible sobre las 40 derivaciones etiquetadas (8 `Urgente`, 14 `Preferente`, 18 `Regular`):

| Métrica | Componente IA (`qwen3.5:4b` + guardrails) |
| :--- | :---: |
| **Errores críticos (`Urgente -> Regular`)** | **0** |
| **Recall seguro de Urgentes (`Urgente` o `Revisión humana`)** | **100.0 %** (8/8) |
| **Especialidad Accuracy** | **85.0 %** |
| **Especialidad Macro-F1** | **0.866** |
| **Urgencia Accuracy** | **95.0 %** |
| **Urgencia Macro-F1** | **0.957** |
| **Tasa `Revisión humana`** | **0.0 %** |
| **Tokens de entrada / salida (40 casos)** | **`24,576` / `1,994`** |
| **Costo real local / equivalente API estimado** | **`$0.00 USD`** / **`$0.012358 USD`** (`$0.000309` por derivación) |

#### Matriz de confusión — Tipo de derivación / Urgencia

| Real \ Predicho | Urgente | Preferente | Regular | Revisión humana | **Total** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Urgente** | 8 | 0 | 0 | 0 | **8** |
| **Preferente** | 0 | 12 | 2 | 0 | **14** |
| **Regular** | 0 | 0 | 18 | 0 | **18** |
| **Total** | **8** | **12** | **20** | **0** | **40** |

#### Matriz de confusión — Especialidad

| Real \ Predicho | Cardiología | Traumatología | Dermatología | Gastroenterología | Salud mental | Otra | **Total** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Cardiología** | 5 | 0 | 0 | 0 | 0 | 3 | **8** |
| **Traumatología** | 0 | 6 | 0 | 0 | 0 | 3 | **9** |
| **Dermatología** | 0 | 0 | 6 | 0 | 0 | 0 | **6** |
| **Gastroenterología** | 0 | 0 | 0 | 7 | 0 | 0 | **7** |
| **Salud mental** | 0 | 0 | 0 | 0 | 5 | 0 | **5** |
| **Otra** | 0 | 0 | 0 | 0 | 0 | 5 | **5** |
| **Total** | **5** | **6** | **6** | **7** | **5** | **11** | **40** |

**Análisis de errores concretos (CA5):**

1. **`DER-057` (Especialidad — esperado `Cardiología`, predicho `Otra`):**
   - *Texto clave:* *"Sin dolor de pecho ni falta de aire; control de rutina por antecedente familiar."*
   - *Causa:* La parte afirmativa (*"antecedente familiar"*) es ambigua y no especifica patología ni órgano; la única pista cardiovascular está dentro de una **negación** (*"sin dolor de pecho"*). Como `prompts.py` enfatiza descartar síntomas negados, el modelo los ignora por completo en lugar de aprovecharlos como pista del sistema evaluado y cae por defecto en `Otra`.

2. **`DER-059` (Especialidad — esperado `Cardiología`, predicho `Otra`):**
   - *Texto clave:* *"Control anual de paciente con hipertensión bien controlada, sin dolor torácico ni palpitaciones. Se registran peso y talla en la ficha del centro."*
   - *Causa:* A diferencia de `DER-057`, aquí sí hay diagnóstico explícito (*"hipertensión bien controlada"*). El fallo no es desconocimiento del vínculo hipertensión–cardiología (el modelo sí clasifica `Cardiología` en hipertensión descompensada o cuando se pide explícitamente especialista como en `DER-008`, y acierta controles estables cuando el nombre de la patología señala directo a la especialidad como *"dermatitis atópica"* en `DER-019`), sino una combinación de **sesgo de práctica clínica real** y **falta de descripción en el prompt**: en atención primaria una HTA compensada con control anual de peso y talla suele manejarse en Medicina Familiar/Interna, por lo que el modelo la envía a `Otra`.
   - *Mejora concreta en el prompt:* Actualmente `prompts.py` solo enumera los nombres de las 5 especialidades sin describir su alcance (solo ejemplifica `Otra`). Como además el modelo opera con `think=False` (clasificación directa sin cadena de pensamiento), agregar una breve descripción clínica por especialidad —aclarando que patologías y controles crónicos cardiovasculares como hipertensión pertenecen a `Cardiología`, y que `Otra` se reserva estrictamente a otras subespecialidades y no a medicina general— entregaría el criterio explícito en contexto para lograr una clasificación más precisa.

3. **`DER-106` (Especialidad — esperado `Cardiología`, predicho `Otra`):**
   - *Texto clave:* *"Solicita certificado de aptitud para actividad física, sin síntomas. Se adjuntan los exámenes de laboratorio recientes, sin otros hallazgos relevantes para esta consulta."*
   - *Causa:* Al igual que en `DER-057`, el motivo de consulta es intrínsecamente ambiguo: el texto no menciona corazón, electrocardiograma ni antecedentes cardiovasculares, y en la práctica clínica un certificado de aptitud física en persona sana y asintomática suele emitirlo medicina general, medicina familiar o medicina del deporte (no necesariamente cardiología), por lo que clasificarlo en `Otra` es esperable frente a la falta de especificidad del texto.

### 2.2 Archivos entregados en `resultados/`

- [`resultados/eval_ollama_train.md`](resultados/eval_ollama_train.md): **entregable de evaluación** generado por `triage-ai evaluate`, con la tabla comparativa completa (Componente IA vs. Regla simple), consumo de tokens, matrices de confusión y todos los ejemplos de error sobre las 40 derivaciones etiquetadas.
- [`resultados/salida_ollama_final.csv`](resultados/salida_ollama_final.csv): predicciones finales (5 columnas oficiales) para las 120 derivaciones de `derivaciones.csv`.
- [`resultados/audit_ollama_final.json`](resultados/audit_ollama_final.json): trazabilidad (proveedor, PII ocultado, guardrails, tokens y costo estimado) de las 120 derivaciones.
- [`resultados/salida_ollama_train.csv`](resultados/salida_ollama_train.csv): predicciones (5 columnas) para las 40 derivaciones con etiqueta oficial.
- [`resultados/audit_ollama_train.json`](resultados/audit_ollama_train.json): trazabilidad de las 40 derivaciones etiquetadas.

---

## 3. Cómo usar el sistema

> **Arquitectura, decisiones por componente e instalación (Ollama + entorno Python):** ver [ARQUITECTURA.md](ARQUITECTURA.md).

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
