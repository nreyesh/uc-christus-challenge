# 07: Evaluación cuantitativa (`triage-ai evaluate`), matrices de confusión y `README.md` final (R5, CA5)

**What to build:** Entregar el subcomando reproducible `triage-ai evaluate` que evalúa las predicciones del componente IA y de la regla simple frente a las 40 derivaciones etiquetadas con métricas justificadas de seguridad clínica y calidad operativa, incluyendo matrices de confusión de Urgencia y Especialidad con totales marginales a nivel de fila y de columna más el gran total, junto con un `README.md` listo para entrega que documente la arquitectura, instalación, uso, costo estimado por derivación, tabla comparativa IA vs. regla simple y 3 errores explicados (CA5).

**Blocked by:** 06: Enrutamiento automático y respaldo garantizado (`--provider auto|ollama|rules`, CA4)

**Status:** done

- [x] Ejecutar `triage-ai evaluate --input <derivaciones.csv> --labels <etiquetas.csv> --predictions <salida.csv>` calcula y muestra para el componente IA y para la regla simple: conteo de errores críticos (`Urgente -> Regular`), *recall* seguro de urgentes (`Urgente` o `Revisión humana`), *precision* macro, *recall* macro y *macro-F1* de especialidad y urgencia, y porcentaje enviado a `Revisión humana`.
- [x] La salida de evaluación incluye las matrices de confusión de **Urgencia** y **Especialidad** (para el componente evaluado y la regla simple) con **totales por fila, totales por columna y gran total**.
- [x] El comando identifica y lista los casos con error (esperado vs. predicho y explicación) para facilitar la auditoría clínica y el análisis de fallos sin modificar los archivos fuente del desafío.
- [x] El `README.md` incluye: explicación del diseño modular y las 4 etapas sobre CSV, guía de instalación y uso (con Ollama local y respaldo por reglas), costo estimado por derivación (R6), justificación de métricas, resultados comparativos IA vs. regla simple y 3 errores concretos explicados (CA5).
- [x] Existen pruebas automatizadas de evaluación (CA5) que validan el cálculo correcto de todas las métricas, las matrices de confusión con sus totales por fila y por columna, y la detección de errores críticos completamente offline.
