# 04: Clasificador primario con API gratuita de Gemini y control de cuota

**What to build:** Permitir clasificar derivaciones con la API de Gemini ejecutable desde la CLI (`triage-ai run --provider gemini`) usando un prompt clínico alineado únicamente a la guía de urgencia y salida estructurada hacia los valores permitidos. El cliente procesa una derivación por llamada, respeta una pausa mínima configurable para el *free tier*, realiza 1 a 2 reintentos cortos ante errores `429` antes de propagar el fallo y estima el costo por derivación en la auditoría.

**Blocked by:** 02: Flujo completo sobre CSV con regla simple (`triage-ai run --provider rules`)

**Status:** done

- [x] El prompt clínico se basa exclusivamente en la guía de urgencia y reglas generales (sin filtrar casos ni etiquetas del set de evaluación) e incorpora el rango etario cuando está disponible.
- [x] El proveedor Gemini solicita salida estructurada compatible con el contrato de predicción y respeta el timeout configurado.
- [x] El cliente aplica el intervalo mínimo configurable entre llamadas (`GEMINI_MIN_INTERVAL_SECONDS`) y realiza 1–2 reintentos cortos con espera ante errores de cuota `429` antes de fallar.
- [x] Cuando la respuesta incluye uso de tokens, se registra el costo estimado en USD en los metadatos de auditoría sin modificar las 5 columnas de `salida.csv`.
- [x] Pruebas automatizadas con *mocks* (100 % offline) verifican que Gemini solo recibe texto ya anonimizado (CA2), maneja reintentos `429`, respeta timeouts y parsea correctamente la respuesta estructurada.
