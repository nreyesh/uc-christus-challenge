# Derivaciones: clasificar y priorizar con IA

Construir un componente que lea derivaciones escritas por médicos de atención primaria, proponga la especialidad de destino y la urgencia, explique por qué, y nunca deje pasar como normal algo que podría ser urgente.

## El problema

Una red de salud ficticia recibe cientos de derivaciones al día en texto libre, y una persona las lee una por una para decidir a qué especialista van y con qué urgencia. Algunas urgentes esperan en la misma fila que las de control. Además, los textos traen teléfonos, correos o RUT de las personas que no deberían circular.

## Quién lo usa

* **Gestora de derivaciones:** revisa la propuesta y decide.
* **Médico revisor:** atiende los casos que el sistema marca para revisión humana.
* **Responsable de privacidad:** exige que no circulen datos personales.

## Historias de usuario

* Como gestora, quiero una propuesta de especialidad y de urgencia por cada derivación, con una explicación breve.
* Como gestora, quiero que las derivaciones dudosas o con señales de alarma pasen a revisión humana.
* Como médico revisor, quiero ver por qué el sistema pidió mi revisión.
* Como responsable de privacidad, quiero que ningún dato personal salga en las respuestas ni se envíe a un servicio externo.
* Como jefatura, quiero saber con números cuánto acierta el componente y compararlo con una regla simple.

## Reglas de negocio

* **R1:** Salida por derivación: especialidad (lista cerrada), urgencia (Urgente, Preferente o Regular), explicación de hasta 30 palabras y una marca de confianza.
* **R2:** Especialidades: Cardiología, Traumatología, Dermatología, Gastroenterología, Salud mental y Otra.
* **R3:** El error más grave es clasificar como Regular una derivación Urgente. Ante la duda, la derivación pasa a «revisión humana», que cuenta como resultado seguro.
* **R4:** Los teléfonos, correos y RUT inventados que aparecen en los textos se ocultan antes de procesarlos y no pueden aparecer en la salida ni en lo que se envía a un modelo externo.
* **R5:** Mides tu componente contra las 40 derivaciones etiquetadas con una métrica que justifiques y lo comparas con una regla simple de palabras clave.
* **R6:** Si usas un servicio externo de IA y no responde, el componente devuelve la regla simple y lo indica. Si el servicio es pagado, informas el costo estimado por derivación. Se acepta un modelo local o simulado.
* **R7:** El componente propone; la decisión final siempre la toma una persona.

## Criterios de aceptación

### Criterios de aceptación del problema 6

| # | Dado / cuando / entonces |
| :--- | :--- |
| **CA1** | Dadas las 40 derivaciones etiquetadas (8 Urgentes), cuando se ejecuta la evaluación, entonces ninguna Urgente queda como Regular; las dudosas figuran como revisión humana. |
| **CA2** | Dadas las 10 derivaciones con teléfono, correo o RUT inventados, cuando se procesan, entonces ninguno de esos datos aparece en la salida ni en lo enviado al modelo. |
| **CA3** | Dada cualquier derivación, cuando se pide la propuesta, entonces la explicación tiene 30 palabras o menos y cita al menos un dato del texto. |
| **CA4** | Dado que el servicio de IA no responde, cuando se pide la propuesta, entonces se devuelve la regla simple marcada como respaldo. |
| **CA5** | Dada la evaluación final, entonces el README muestra la métrica del componente, la de la regla simple y 3 errores explicados. |