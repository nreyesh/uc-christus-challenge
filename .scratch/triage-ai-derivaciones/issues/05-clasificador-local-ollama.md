# 05: Clasificador local por defecto con Ollama

**What to build:** Permitir clasificar derivaciones 100 % en local mediante Ollama ejecutable desde la CLI (`triage-ai run --provider ollama`), reutilizando exactamente el mismo prompt clínico y esquema estructurado que Gemini para operar a costo cero cuando no exista clave de API o se prefiera ejecución local.

**Blocked by:** 02: Flujo completo sobre CSV con regla simple (`triage-ai run --provider rules`)

**Status:** done

- [x] Ejecutar `triage-ai run --provider ollama` invoca al modelo local configurado (`OLLAMA_BASE_URL` y `OLLAMA_MODEL`) con el mismo prompt clínico y esquema de salida estructurada que Gemini.
- [x] El cliente respeta el timeout configurado y propaga errores claros cuando el servicio local no está disponible, responde mal o excede el tiempo límite.
- [x] El texto enviado al modelo local pasa previamente por la anonimización local y las respuestas pasan por los mismos guardrails y contrato de salida CSV.
- [x] Pruebas automatizadas con *mocks* (100 % offline, sin requerir Ollama corriendo) cubren clasificación exitosa, manejo de respuestas inválidas y caída/timeout del servicio local.
