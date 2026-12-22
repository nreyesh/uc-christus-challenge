# AGENTS.md

Guía operativa para agentes de desarrollo en `uc-christus-challenge` (`triage_ai`): componente en Python (`>=3.11`) que clasifica y prioriza derivaciones clínicas desde CSV con privacidad local, respaldo automático y guardrails de seguridad clínica.

## Comandos principales

```bash
# Entorno e instalación editable (dev incluye pytest y ruff)
source .venv/bin/activate
pip install -e ".[dev]"

# Linting, formato y tests (deben correr 100% offline con mocks)
ruff check .
ruff format --check .
pytest

# Ejecución de la CLI sobre CSV
triage-ai run --input problema-6/06_derivaciones/derivaciones.csv --output salida.csv --provider auto --audit-out audit.json
triage-ai evaluate --input problema-6/06_derivaciones/derivaciones.csv --labels problema-6/06_derivaciones/etiquetas.csv --predictions salida.csv
```

## Arquitectura (Hexagonal KISS)

Las dependencias siempre apuntan hacia `triage_ai/domain/`. `domain/` no puede importar SDKs externos (`ollama`), archivos CSV ni variables de entorno.

```text
triage_ai/
├── config.py        # Settings via pydantic-settings (.env); sincronizado con .env.example
├── cli.py           # Entrypoint argparse (`run` y `evaluate`, sin deps extra)
├── domain/          # Schemas Pydantic y Protocols (`AnonymizerPort`, `ClassifierPort`)
├── privacy/         # Etapa 1: RegexAnonymizer local (entrada y verificación de salida)
├── providers/       # Etapa 2: prompts.py, ollama.py, keyword_rule.py, router.py
├── safety/          # Etapa 3: Guardrails clínicos, límite <=30 palabras y chequeo PII
├── pipeline/        # Etapa 4: csv_io.py (carga/exportación CSV) y runner.py (orquestador)
└── evaluation/      # Métricas contra etiquetas.csv (IA vs regla simple) y reporte de errores
tests/               # Pruebas unitarias y de aceptación mapeadas a CA1–CA5
```

**Flujo de datos (4 etapas):**
`derivaciones.csv` → **1. Carga** (`ReferralRecord`) → **2. Privacidad local** (`RegexAnonymizer`) → **3. Clasificación + Guardrails** (`ProviderRouter` → `SafetyGuardrails`) → **4. Exportación** (`salida.csv` + `--audit-out` opcional).

## Invariantes del dominio y criterios de aceptación

- **Listas cerradas (`domain/schemas.py`):**
  - `Especialidad`: `Cardiología`, `Traumatología`, `Dermatología`, `Gastroenterología`, `Salud mental`, `Otra`.
  - `Urgencia`: `Urgente`, `Preferente`, `Regular`, `Revisión humana`.
- **Contrato estricto de `salida.csv`:** Exactamente 5 columnas: `derivacion_id,especialidad,urgencia,explicacion,confianza`. Nunca añadir columnas extra aquí; toda trazabilidad adicional (`provider_used`, `redacted_counts`, `guardrail_triggered`, `estimated_cost_usd`) va al archivo opcional `--audit-out`.
- **Privacidad local (R4 / CA2):**
  - `RegexAnonymizer` corre **antes** de enviar cualquier texto a Ollama y vuelve a validar `explicacion` antes de exportar.
  - Oculta **correos (`[EMAIL]`), RUT (`[RUT]`) y teléfonos (`[TELEFONO]`)**. Por decisión de proyecto, **no** enmascara nombres propios.
  - **Trampa conocida:** los RUT ficticios en `derivaciones.csv` tienen **dígito verificador inválido a propósito** (`LEEME.txt`). **Nunca** exigir validación módulo 11 en el regex de RUT.
- **Cascada de proveedores y resiliencia (R6 / CA4):**
  - `--provider auto` y `--provider ollama`: `OllamaProvider` (modelo local) → `KeywordRuleClassifier` (`[Respaldo]` ante caídas o timeouts para cumplir R6 y CA4). `--provider rules` ejecuta solo la regla base.
  - Cuando responde `KeywordRuleClassifier` como respaldo, prefijar `explicacion` con `[Respaldo]` respetando el límite de 30 palabras.
- **Guardrails de seguridad clínica (R1, R3 / CA1, CA3):**
  - **CA1 (cero falsos negativos críticos):** ninguna derivación `Urgente` puede quedar como `Regular`.
  - Si `confianza < CONFIDENCE_THRESHOLD` (`0.70`), escalar a `Revisión humana` explicando el motivo.
  - Si un detector local de banderas rojas (con chequeo de negación, p. ej. *"sin dolor de pecho"* ≠ alarma) encuentra señal crítica y el clasificador propuso `Regular`, escalar a `Revisión humana` indicando la señal detectada.
  - **CA3:** `explicacion` debe tener `<= 30` palabras y citar al menos un dato del texto.
- **Evaluación sin data leakage (R5 / CA5):**
  - `problema-6/06_derivaciones/` es **solo lectura**.
  - Nunca copiar casos ni etiquetas de `etiquetas.csv` dentro de prompts, reglas ni guardrails; usar solo `guia_urgencia.md` y conocimiento clínico general.
  - Métricas obligatorias: errores críticos `Urgente -> Regular` (meta `0`), Recall seguro de Urgentes (`Urgente` o `Revisión humana`), Precision (Macro), Recall (Macro) y Macro-F1 (Especialidad y Urgencia), tasa de `Revisión humana`, matrices de confusión (Urgencia y Especialidad) con totales por fila y por columna, y top errores explicados.

## Convenciones y reglas de trabajo

- **KISS y desacoplamiento:** usar `Protocol` en `domain/ports.py` y pasar `edad_rango: str | None = None` en `ClassifierPort.classify()` para no acoplar proveedores al formato CSV.
- **Tipado y estilo:** Python `>=3.11` (`str | None`, `dict[...]`), Pydantic v2 (`BaseModel`, `Field`), validar con `ruff check .` y `ruff format --check .` antes de cerrar cada cambio.
- **Configuración y secretos:** jamás commitear `.env` ni claves reales. Cualquier variable agregada a `triage_ai/config.py` debe reflejarse inmediatamente en `.env.example` con el mismo valor por defecto.
- **Tests (TDD ligero):** escribir pruebas por cada criterio de aceptación (`CA1`–`CA5`) antes o junto a la implementación. Los tests en `tests/` deben ejecutarse completamente offline sin llamadas reales a Ollama.
