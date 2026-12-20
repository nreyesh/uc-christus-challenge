# 06: Enrutamiento automático en cascada y respaldo garantizado (`--provider auto|gemini|ollama`, CA4)

**What to build:** Activar el modo por defecto `triage-ai run --provider auto` con una cascada automática de 3 niveles (usa Gemini cuando existe clave de API y responde; cambia automáticamente al modelo local Ollama si no hay clave de API o si Gemini falla tras sus reintentos; y devuelve la regla simple marcada con `[Respaldo]` cuando ningún servicio de IA responde) y garantizar también que los modos explícitos `--provider gemini` y `--provider ollama` conserven el respaldo a la regla simple (`[Respaldo]`) ante indisponibilidad del modelo (`503 UNAVAILABLE`), errores de red o timeouts sin abortar la ejecución del CSV (R6 / CA4).

**Blocked by:** 03: Guardrails clínicos, límite de explicación y escudo PII en salida (CA1, CA2, CA3), 04: Clasificador primario con API gratuita de Gemini y control de cuota, 05: Clasificador local por defecto con Ollama

**Status:** done

- [x] En modo `auto` con clave de API configurada y Gemini operativo, se utiliza Gemini como proveedor primario y se registra en auditoría.
- [x] En modo `auto` sin clave de API (o cuando Gemini falla/da timeout), se conmuta automáticamente al modelo local Ollama sin interrumpir el procesamiento del CSV.
- [x] Cuando ningún servicio de IA responde (caída/timeout/`503 UNAVAILABLE`), tanto en `--provider auto` como al aislar `--provider gemini` o `--provider ollama`, se devuelve la regla simple prefijando `explicacion` con `[Respaldo]`, registrando `provider_used: "rules"` en auditoría y respetando estrictamente `<= 30` palabras (R6 / CA4).
- [x] Todos los caminos de la cascada (`gemini`, `ollama`, `rules`) pasan por la anonimización local previa y por los guardrails clínicos/PII antes de escribir `salida.csv`.
- [x] Pruebas automatizadas de aceptación para CA4 cubren cada transición de la cascada (incluida regresión por `503 UNAVAILABLE` en `--provider gemini`) 100 % offline y validan que la CLI nunca se detiene por caída de proveedores IA.
