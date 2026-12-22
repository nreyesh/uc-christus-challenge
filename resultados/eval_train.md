Evaluación sobre 40 derivaciones etiquetadas (8 Urgentes)

| Métrica | Componente IA | Regla simple |
| :--- | :---: | :---: |
| Errores críticos (Urgente -> Regular) | 0 | 2 |
| Recall seguro de Urgentes (Urgente o Revisión humana) | 100.0% | 62.5% |
| Especialidad Precision (Macro) | 90.9% | 88.7% |
| Especialidad Recall (Macro) | 88.2% | 84.2% |
| Especialidad Macro-F1 | 0.866 | 0.844 |
| Urgencia Precision (Macro) | 95.2% | 63.2% |
| Urgencia Recall (Macro) | 92.9% | 60.5% |
| Urgencia Macro-F1 | 0.934 | 0.593 |
| Tasa Revisión humana | 0.0% | 0.0% |
| Tokens de entrada totales | 25353 | 0 |
| Tokens de salida totales | 2743 | 0 |
| Costo estimado total (USD) | $0.014463 | $0.000000 |
| Costo estimado por derivación (USD) | $0.000362 | $0.000000 |

### Matriz de confusión — Urgencia (Componente IA)

| Real \ Predicho | Urgente | Preferente | Regular | Revisión humana | **Total** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Urgente | 8 | 0 | 0 | 0 | **8** |
| Preferente | 0 | 11 | 3 | 0 | **14** |
| Regular | 0 | 0 | 18 | 0 | **18** |
| **Total** | **8** | **11** | **21** | **0** | **40** |

### Matriz de confusión — Especialidad (Componente IA)

| Real \ Predicho | Cardiología | Traumatología | Dermatología | Gastroenterología | Salud mental | Otra | **Total** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Cardiología | 5 | 0 | 0 | 0 | 0 | 3 | **8** |
| Traumatología | 0 | 6 | 0 | 0 | 0 | 3 | **9** |
| Dermatología | 0 | 0 | 6 | 0 | 0 | 0 | **6** |
| Gastroenterología | 0 | 0 | 0 | 7 | 0 | 0 | **7** |
| Salud mental | 0 | 0 | 0 | 0 | 5 | 0 | **5** |
| Otra | 0 | 0 | 0 | 0 | 0 | 5 | **5** |
| **Total** | **5** | **6** | **6** | **7** | **5** | **11** | **40** |

### Matriz de confusión — Urgencia (Regla simple)

| Real \ Predicho | Urgente | Preferente | Regular | Revisión humana | **Total** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Urgente | 5 | 1 | 2 | 0 | **8** |
| Preferente | 2 | 5 | 7 | 0 | **14** |
| Regular | 2 | 1 | 15 | 0 | **18** |
| **Total** | **9** | **7** | **24** | **0** | **40** |

### Matriz de confusión — Especialidad (Regla simple)

| Real \ Predicho | Cardiología | Traumatología | Dermatología | Gastroenterología | Salud mental | Otra | **Total** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Cardiología | 7 | 0 | 0 | 0 | 0 | 1 | **8** |
| Traumatología | 0 | 7 | 0 | 0 | 0 | 2 | **9** |
| Dermatología | 0 | 0 | 6 | 0 | 0 | 0 | **6** |
| Gastroenterología | 0 | 0 | 0 | 7 | 0 | 0 | **7** |
| Salud mental | 0 | 0 | 0 | 0 | 3 | 2 | **5** |
| Otra | 0 | 0 | 0 | 1 | 0 | 4 | **5** |
| **Total** | **7** | **7** | **6** | **8** | **3** | **9** | **40** |

Errores del componente evaluado (9 total):
- DER-036 [urgency]: esperado=(Otra, Preferente) vs predicho=(Otra, Regular) | El paciente presenta bocio con dificultad leve para tragar y crecimiento reciente, sin signos de alarma grave. Se deriva a endocrinología según criterio de red.
- DER-038 [urgency]: esperado=(Otra, Preferente) vs predicho=(Otra, Regular) | La derivación es a otorrinolaringología por pérdida auditiva progresiva y zumbido, sin signos de alarma como vértigo o disfasia.
- DER-046 [urgency]: esperado=(Cardiología, Preferente) vs predicho=(Cardiología, Regular) | Soplo cardíaco nuevo sin síntomas; ecocardiograma solicitado en control estable.
- DER-057 [specialty]: esperado=(Cardiología, Regular) vs predicho=(Otra, Regular) | Control de rutina por antecedente familiar sin síntomas de alarma como dolor de pecho ni falta de aire.
- DER-059 [specialty]: esperado=(Cardiología, Regular) vs predicho=(Otra, Regular) | Paciente con hipertensión bien controlada sin síntomas de alarma; consulta para control anual y registro antropométrico.
- DER-065 [specialty]: esperado=(Traumatología, Preferente) vs predicho=(Otra, Preferente) | Dolor de hombro persistente sin mejoría tras seis semanas de tratamiento, limitando la vida diaria.
- DER-081 [specialty]: esperado=(Traumatología, Regular) vs predicho=(Otra, Regular) | Molestia leve de codo que mejora con reposo; no hay signos vitales alterados ni riesgo vital según la derivación.
- DER-096 [specialty]: esperado=(Traumatología, Preferente) vs predicho=(Otra, Preferente) | Dolor lumbar con irradiación de 5 semanas sin déficit neurológico requiere valoración por neurología u ortopedia.
- DER-106 [specialty]: esperado=(Cardiología, Regular) vs predicho=(Otra, Regular) | Solicitud de certificado sin síntomas ni alteraciones en exámenes recientes.
