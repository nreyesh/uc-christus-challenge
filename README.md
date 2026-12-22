# Triage AI — Clasificador y priorizador de derivaciones clínicas

## 1. Decisiones técnicas y uso de IA

1. **Arquitectura elegida y modelo de priorización**

   Diseñé un flujo modular de **4 etapas** que corre 100 % en local (`Ollama + qwen3.5:4b`, costo real `$0.00 USD`). Mantuve un conteo de tokens y estimé un costo para simular el de una API comercial (`$0.30/1M` entrada, `$2.50/1M` salida) según R6.

   - **Etapa 1 — Carga del CSV:** lee texto libre y `edad_rango`, pasando el rango etario como parámetro opcional sin acoplar los clasificadores al CSV.
   - **Etapa 2 — Privacidad local determinista:** elegí regex con *placeholders* (`[EMAIL]`, `[RUT]`, `[TELEFONO]`) en vez de NER/Presidio para operar sin dependencias pesadas, con determinismo auditable, conservando la sintaxis para el LLM y sin borrar epónimos clínicos. Supuestos:
     - *Orden:* correos primero, para que patrones numéricos no corten emails con dígitos.
     - *RUT sin validar dígito verificador:* no se valida matemáticamente el RUT porque los datos de prueba traen dígitos verificadores inválidos a propósito (`LEEME.txt`). Por eso se detecta solo por formato: si viene después de `"RUT"` o `"RUN"` se oculta aunque no tenga guion (ej. `RUT 12345678K`), y si aparece solo en el texto se exige guion (ej. `12.345.678-9`) para no confundirlo con cifras médicas.
     - *Teléfono:* tras palabra clave (`fono`, `teléfono`, `cel`, `contacto`, `whatsapp`) o formato local (`+56`, `9 XXXX XXXX`, `(2) 2XXX XXXX`).
     - *Nombres propios intactos y doble chequeo:* R4 y CA2 solo exigen ocultar teléfonos, correos y RUT (aunque `LEEME.txt` menciona nombres ficticios). Decidí no ocultarlos con reglas simples para no borrar por error términos médicos o síndromes, dejando el módulo preparado por si a futuro se agrega un detector de nombres. Además, el mismo filtro revisa `explicacion` antes de guardar el CSV.
   - **Etapa 3 — Clasificación local con respaldo automático:** `qwen3.5:4b` usa formato JSON estricto y `temperature=0` para respuestas consistentes. Se configuró con `think=False` y un tiempo máximo de espera de `60 s` porque, con su razonamiento interno activado, consumía los tokens antes de escribir el JSON y devolvía respuestas vacías o superaba el límite inicial (`30 s`). Si Ollama está apagado, supera los `60 s` o entrega un JSON inválido, el programa no se detiene: resuelve **solo esa derivación** con la regla simple de palabras clave y en la siguiente fila vuelve a intentar con Ollama (tanto en modo automático como al pedir Ollama directamente). Como `salida.csv` solo admite 5 columnas fijas, esas filas llevan **`[Respaldo]` al inicio de `explicacion`** (p. ej. `"[Respaldo] Regla por palabras clave: se menciona 'dolor de pecho'..."`) y `"provider_used": "rules"` en `audit.json`.
   - **Etapa 4 — Red de seguridad clínica y exportación:** apliqué **3 controles deterministas** sobre cada propuesta, descartando usar solo umbral de confianza (falla ante sobreconfianza del LLM) o forzar directo a `Urgente` (viola R3/R7 y saturaría urgencias). Límites honestos:
     - *Señales de alarma con negación literal:* busca coincidencias en una lista fija de síntomas críticos y escala `Regular → Revisión humana`, salvo negación de otra lista fija (*"sin"*, *"niega"*, *"no presenta"*) en los 45 caracteres previos de la misma cláusula. No comprende lenguaje: fuera de esas listas, no cambia la propuesta.
     - *Umbral de confianza (`0.70`):* escala `confianza < 0.70` a `Revisión humana` indicando el motivo; asume calibración (confianzas `0.92–0.98` no lo disparan).
     - *Explicación `<= 30` palabras y contrato separado:* si falta una palabra clínica del texto (≥4 letras sin *stopwords*), reserva espacio para citar un extracto antes de recortar; reaplica PII y evita duplicar `[Respaldo]`. `salida.csv` conserva 5 columnas fijas y la trazabilidad va en `audit.json`.
   - **Modelo de priorización y criterio de evaluación:** en derivaciones clínicas no todos los errores pesan igual: dejar un caso `Urgente` como `Regular` pone en riesgo al paciente y es el error más grave, mientras que enviar un caso dudoso a `Revisión humana` es seguro porque siempre decide una persona (R7). Las instrucciones del modelo usan solo `guia_urgencia.md` (sin copiar casos ni respuestas de `etiquetas.csv` para evitar sobreajuste). Por eso se mide primero **`0` errores críticos** (`Urgente → Regular`) y cuántas urgencias quedan cubiertas de forma segura (*Recall seguro de Urgentes*), junto con `Precision (Macro)`, `Recall (Macro)` y `Macro-F1`, que dan el mismo peso a cada categoría en vez de un porcentaje global de aciertos que podría esconder fallos en especialidades o urgencias con pocos casos.

2. **Cómo validé los casos límite**

   Validé en dos niveles complementarios:

   - **Nivel 1 — Pruebas offline (`pytest`, 19 tests) y revisión cruzada:**
     - *Privacidad y RUT inválidos (CA2):* un test recorre las **120 filas** de `derivaciones.csv`, confirma las **10 filas con PII** (`3` correos, `2` RUT, `5` teléfonos), cero fugas de patrones o números largos, nombres intactos y escudo de salida con PII inyectado.
     - *Caídas y timeouts de Ollama (CA4):* probé la CLI contra puerto cerrado (`127.0.0.1:1`) y simulé `TimeoutError`, `ConnectionError` y JSON inválido en `--provider auto` y `--provider ollama`, validando continuidad y prefijo `[Respaldo]`.
     - *Bordes no disparados por sobreconfianza (CA1 y CA3):* usé *mocks* con fallos deliberados (`"vómitos con sangre"` como `Regular`, `confianza = 0.55`, `>35` palabras sin cita) y frases negadas (*"sin dolor de pecho"*, *"sin sangrado"*, *"sin ideas de hacerse daño"*), confirmando escalamiento seguro, cita preservada y cero falsas alarmas.
     - *Defectos atrapados antes del LLM:* una revisión cruzada detectó que truncar a 30 palabras cortaba la cita añadida y que `[Respaldo]` podía duplicarse junto a un guardrail; ambos quedaron con tests de regresión.
   - **Nivel 2 — Validación manual, corrida real en GPU y auditorías:**
     - *Prueba manual de privacidad:* creé [test_privacy_anonymizer.ipynb](triage_ai/test_privacy_anonymizer.ipynb) sobre `derivaciones.csv` para mutar e inspeccionar las 10 filas con PII.
     - *Evaluación controlada y corrida completa (CA1 y CA5):* evalué las **40 derivaciones etiquetadas** (sin tocar `problema-6/`), logrando **`0` urgentes como `Regular` (`8/8`)**, y luego las **120** verificando 5 columnas, 10 filas anonimizadas, `<= 30` palabras y recuperación en vivo ante un timeout inicial.
     - *Auditoría de sobreconfianza y leakage:* revisé [audit.json](resultados/audit.json) y [audit_train.json](resultados/audit_train.json) confirmando que `0.0 %` en `Revisión humana` refleja confianzas `0.92–0.98`, y crucé la lista de alarmas contra `guia_urgencia.md` y `derivaciones.csv` verificando **`0` guardrails activados en las 120 filas** (las métricas provienen 100 % de `qwen3.5:4b`).

3. **Qué herramientas de IA usé y qué corregí manualmente**

   - **Herramientas y método:** **Ollama (`qwen3.5:4b`)** en el producto y **Antigravity** como asistente de desarrollo; criterio clínico, alcance y validación fueron míos. Antes de codear, cuestioné cada decisión con el asistente y fijé invariantes en [AGENTS.md](AGENTS.md); dividí el trabajo en tickets verticales en `.scratch/` (7 iniciales, 6 tras retirar la API externa) ligados a `CA1`–`CA5`, avanzando con pruebas offline primero, cambios mínimos y revisión cruzada (reglas vs. alcance) antes de probar en GPU.
   - **Qué decidí, cuestioné y corregí manualmente:**
     - *Simplificación 100 % local:* retiré la API externa original, sus dependencias, su ticket y referencias antiguas.
     - *Calibración de `qwen3.5:4b`:* probé `think=True` con `timeout=60 s` y `num_predict=2048` en GPU antes de descartarlo; confirmé timeouts y JSON vacío bajo esquema, fijé `think=False`, normalicé `confianza: 95 → 0.95` (schema y prompt) y corregí el README donde figuraba `think=True`.
     - *Resiliencia y precisión técnica:* corregí el respaldo automático para que tampoco falle al pedir Ollama directamente (R6/CA4), definí no ocultar nombres propios con reglas simples y corregí redacciones para dejar claro que el guardia compara listas literales y no "comprende" lenguaje.
     - *Métricas, costos y auditoría clínica:* reemplacé la tasa global por `Precision (Macro)`, `Recall (Macro)` y `Macro-F1` con matrices con totales marginales; sumé tokens y costo equivalente (`$0.014463 USD` en 40 casos; `$0.00` real); audité *data leakage*; y analicé los errores (`DER-057`, `DER-059`, `DER-106`; `DER-036`, `DER-038`, `DER-046`), optando por documentar mejoras al prompt sin sobreajustarlo a `etiquetas.csv`.
     - *Curación editorial:* traduje jerga para el revisor, ubiqué `[Respaldo]` en la arquitectura y separé módulos, instalación y uso en [ARQUITECTURA.md](ARQUITECTURA.md).

---

## 2. Resultados medidos y entregables

> **Reporte completo del entregable:** El archivo [`resultados/eval_train.md`](resultados/eval_train.md) contiene la **tabla comparativa completa de resultados** (Componente IA vs. Regla simple), las matrices de confusión de ambos motores y el **listado íntegro de ejemplos de error** generados por `triage-ai evaluate` sobre las 40 derivaciones etiquetadas.

### 2.1 Resultados medidos (`qwen3.5:4b` local)

Evaluación reproducible sobre las 40 derivaciones etiquetadas (8 `Urgente`, 14 `Preferente`, 18 `Regular`):

| Métrica | Componente IA (`qwen3.5:4b` + guardrails) |
| :--- | :---: |
| **Errores críticos (`Urgente -> Regular`)** | **0** |
| **Recall seguro de Urgentes (`Urgente` o `Revisión humana`)** | **100.0 %** (8/8) |
| **Especialidad Precision (Macro)** | **90.9 %** |
| **Especialidad Recall (Macro)** | **88.2 %** |
| **Especialidad Macro-F1** | **0.866** |
| **Urgencia Precision (Macro)** | **95.2 %** |
| **Urgencia Recall (Macro)** | **92.9 %** |
| **Urgencia Macro-F1** | **0.934** |
| **Tasa `Revisión humana`** | **0.0 %** |
| **Tokens de entrada / salida (40 casos)** | **`25,353` / `2,743`** |
| **Costo real local / equivalente API estimado** | **`$0.00 USD`** / **`$0.014463 USD`** (`$0.000362` por derivación) |

#### Matriz de confusión — Tipo de derivación / Urgencia

| Real \ Predicho | Urgente | Preferente | Regular | Revisión humana | **Total** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Urgente** | 8 | 0 | 0 | 0 | **8** |
| **Preferente** | 0 | 11 | 3 | 0 | **14** |
| **Regular** | 0 | 0 | 18 | 0 | **18** |
| **Total** | **8** | **11** | **21** | **0** | **40** |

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

**Conclusiones generales tras revisar los errores:**

- **Clasificación de especialidad:** se sospecha que los desvíos se explican por una descripción insuficiente en el prompt. Si bien se puede asumir que el modelo maneja asociaciones clinicas básicas (p. ej., *hipertensión* → `Cardiología`), por la clasificacion correcta de alguna afecciones descrita,  en controles estables (como `DER-059`) los envía a `Otra` aunque la etiqueta esperada siga siendo una especialidad (`Cardiología`). Bajo ese supuesto, precisar ese alcance en el prompt e instruir al modelo a elegir la especialidad más cercana a la afección descrita debería reducir estos errores.

- **Clasificación de urgencia:** los 3 desvíos de `Preferente` a `Regular` (`DER-036`, `DER-038`, `DER-046`) evidencian un **conflicto en las definiciones de `guia_urgencia.md` entre `Preferente` y `Regular`**: frases como *"molestias leves"*, *"control de una condición estable"* y *"sin síntomas de alarma"* se solapan con cuadros que también tienen evolución o novedad clínica. En `DER-036`, *"dificultad leve"* choca con el crecimiento del bocio; en `DER-038` (*"pérdida progresiva"*) y `DER-046` (*"soplo nuevo"*), la ausencia de alarma vital lleva al modelo a saltar directo a `Regular`. Para resolver esa ambigüedad sin agregar reglas específicas del dataset, convendría explicitar un **orden jerárquico** en el prompt: descartar primero `Urgente`, luego `Preferente` (progresión, cambio o hallazgo nuevo) y solo por descarte asignar `Regular`.


### 2.2 Archivos entregados en `resultados/`

- [`resultados/eval_train.md`](resultados/eval_train.md): **entregable de evaluación** generado por `triage-ai evaluate`, con la tabla comparativa completa (Componente IA vs. Regla simple), consumo de tokens, matrices de confusión y todos los ejemplos de error sobre las 40 derivaciones etiquetadas.
- [`resultados/salida.csv`](resultados/salida.csv): predicciones finales (5 columnas oficiales) para las 120 derivaciones de `derivaciones.csv`.
- [`resultados/audit.json`](resultados/audit.json): trazabilidad (proveedor, PII ocultado, guardrails, tokens y costo estimado) de las 120 derivaciones.
- [`resultados/salida_train.csv`](resultados/salida_train.csv): predicciones (5 columnas) para las 40 derivaciones con etiqueta oficial.
- [`resultados/audit_train.json`](resultados/audit_train.json): trazabilidad de las 40 derivaciones etiquetadas.

---

> **Arquitectura, decisiones por componente, instalación (Ollama + entorno Python) y guía de uso:** ver [ARQUITECTURA.md](ARQUITECTURA.md).
