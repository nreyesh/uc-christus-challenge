# 03: Guardrails clínicos, límite de explicación y escudo PII en salida (CA1, CA2, CA3)

**What to build:** Incorporar una capa determinista de seguridad clínica y privacidad al flujo principal para que toda propuesta —venga de IA o de reglas— pase por tres controles antes de exportarse: escalar a `Revisión humana` (explicando el motivo al médico revisor) ante confianza inferior al umbral configurado (`0.70`) o cuando una señal de alarma no negada contradiga una clasificación `Regular`; asegurar que la explicación tenga 30 palabras o menos citando al menos un dato del texto; y bloquear cualquier fuga residual de correo, RUT o teléfono en la salida.

**Blocked by:** 02: Flujo completo sobre CSV con regla simple (`triage-ai run --provider rules`)

**Status:** done

- [x] Si un clasificador devuelve confianza menor a `CONFIDENCE_THRESHOLD` (`0.70`), la urgencia final pasa a `Revisión humana` y la explicación indica claramente el motivo para el médico revisor.
- [x] Si el texto contiene una señal de alarma crítica no negada y el clasificador propuso `Regular`, la urgencia final se escala a `Revisión humana` explicando la señal detectada (CA1: cero urgentes como `Regular`).
- [x] Los síntomas negados explícitamente (por ejemplo, «sin dolor de pecho» o «sin sangrado») no disparan falsas alarmas en el detector de banderas rojas.
- [x] Toda explicación exportada cumple estrictamente `<= 30` palabras, incluye al menos un dato del texto original (CA3) y queda libre de correos, RUT o teléfonos tras una verificación de salida (CA2).
- [x] La activación de guardrails queda registrada en el reporte de auditoría opcional y cubierta por pruebas unitarias y de aceptación (CA1, CA2, CA3) ejecutables offline.
