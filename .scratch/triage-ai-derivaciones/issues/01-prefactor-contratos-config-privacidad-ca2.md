# 01: Prefactor de contratos de dominio, configuración y validación de privacidad (CA2)

**What to build:** Dejar preparados los contratos del dominio y la configuración del proyecto para que las siguientes funcionalidades puedan consumir el rango etario del paciente, registrar trazabilidad de auditoría y operar con ajustes sincronizados de proveedores y tasa de llamadas; además, garantizar mediante pruebas automatizadas que la capa de privacidad local oculta correos, RUT (incluso con dígito verificador inválido) y teléfonos en las 10 derivaciones con datos personales del conjunto de prueba.

**Blocked by:** None (can start immediately)

**Status:** done

- [x] El contrato de clasificación acepta opcionalmente el rango etario del paciente sin acoplarse al formato CSV, y existen modelos de dominio para representar una derivación de entrada y una entrada de auditoría.
- [x] La configuración del proyecto y el archivo de ejemplo de variables de entorno están sincronizados con el mismo modelo Gemini por defecto e incluyen el intervalo mínimo configurable entre llamadas al *free tier*.
- [x] El repositorio ignora secretos locales, entornos virtuales y artefactos generados (`.env`, entornos virtuales, cachés y CSV de salida).
- [x] Las pruebas automatizadas de CA2 verifican sobre las 10 derivaciones con PII del dataset que ningún correo, RUT (incluyendo los de dígito verificador inválido) ni teléfono sobrevive tras la anonimización local, manteniendo intencionalmente sin enmascarar los nombres propios según decisión del proyecto.
- [x] Todas las pruebas, el linter y el chequeo de formato pasan completamente offline.
