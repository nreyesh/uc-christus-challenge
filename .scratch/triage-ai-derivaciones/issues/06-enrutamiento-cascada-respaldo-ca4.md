# 06: Enrutamiento automático y respaldo garantizado (`--provider auto|ollama|rules`, CA4)

**What to build:** Activar el modo por defecto `triage-ai run --provider auto` con respaldo automático (usa el modelo local Ollama cuando responde; y devuelve la regla simple marcada con `[Respaldo]` ante errores de red, timeouts o respuestas inválidas) y garantizar también que `--provider ollama` conserve el respaldo a la regla simple (`[Respaldo]`) sin abortar la ejecución del CSV (R6 / CA4).

**Blocked by:** 03: Guardrails clínicos, límite de explicación y escudo PII en salida (CA1, CA2, CA3), 05: Clasificador local por defecto con Ollama

**Status:** done

- [x] En modo `auto` con Ollama operativo, se utiliza Ollama como proveedor primario y se registra en auditoría.
- [x] Cuando Ollama no responde (caída/timeout/respuesta inválida), tanto en `--provider auto` como en `--provider ollama`, se devuelve la regla simple prefijando `explicacion` con `[Respaldo]`, registrando `provider_used: "rules"` en auditoría y respetando estrictamente `<= 30` palabras (R6 / CA4).
- [x] Todos los caminos (`ollama`, `rules`) pasan por la anonimización local previa y por los guardrails clínicos/PII antes de escribir `salida.csv`.
- [x] Pruebas automatizadas de aceptación para CA4 cubren cada transición del respaldo 100 % offline y validan que la CLI nunca se detiene por caída del proveedor IA.
