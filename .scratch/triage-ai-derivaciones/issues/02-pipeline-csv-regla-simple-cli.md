# 02: Flujo completo sobre CSV con regla simple (`triage-ai run --provider rules`)

**What to build:** Habilitar el primer flujo completo ejecutable de extremo a extremo desde la línea de comandos (`triage-ai run --provider rules`): cargar derivaciones desde un CSV, anonimizar cada texto localmente antes de clasificarlo, proponer especialidad, urgencia, explicación breve con cita textual y confianza mediante la regla simple de palabras clave, y exportar un `salida.csv` válido con las 5 columnas exactas del formato oficial más un reporte de auditoría opcional (`--audit-out`).

**Blocked by:** 01: Prefactor de contratos de dominio, configuración y validación de privacidad (CA2)

**Status:** done

- [x] Ejecutar `triage-ai run --input <csv> --output <salida.csv> --provider rules` procesa todas las filas del CSV y genera un archivo con exactamente las 5 columnas oficiales (`derivacion_id`, `especialidad`, `urgencia`, `explicacion`, `confianza`).
- [x] Todos los valores de `especialidad` pertenecen a la lista cerrada de 6 especialidades, todos los de `urgencia` a los 4 niveles permitidos y `confianza` está en el rango `0.0` a `1.0`.
- [x] La anonimización local se ejecuta antes de invocar al clasificador, garantizando que el clasificador nunca reciba teléfonos, correos ni RUT reales.
- [x] Al pasar `--audit-out`, se genera un reporte separado con el proveedor usado y el conteo de datos personales ocultados por derivación sin añadir columnas extra a `salida.csv`.
- [x] Existen pruebas automatizadas de extremo a extremo sobre el flujo CSV + CLI (100 % offline) y pasan junto con el linter y formato.
