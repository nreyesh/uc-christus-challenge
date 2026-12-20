import re
from typing import ClassVar

from triage_ai.domain.schemas import Especialidad, ModelPrediction, Urgencia


class KeywordRuleClassifier:
    """Clasificador simple por palabras clave basado en guia_urgencia.md (baseline y respaldo)."""

    provider_name = "rules"

    _SPECIALTY_KEYWORDS: ClassVar[tuple[tuple[Especialidad, tuple[str, ...]], ...]] = (
        (
            "Cardiología",
            (
                "pecho",
                "torácico",
                "toracico",
                "precordial",
                "palpitaciones",
                "hipertensión",
                "hipertension",
                "cardíac",
                "cardiac",
                "arritmia",
                "infarto",
                "angina",
                "electrocardiograma",
                "soplo",
                "presión arterial",
                "presion arterial",
                "síncope",
                "sincope",
                "desmayo",
            ),
        ),
        (
            "Traumatología",
            (
                "fractura",
                "rodilla",
                "hombro",
                "columna",
                "lumbar",
                "esguince",
                "luxación",
                "luxacion",
                "articulación",
                "articulacion",
                "tobillo",
                "muñeca",
                "cadera",
                "trauma",
                "caída",
                "caida",
                "esfínter",
                "esfinter",
                "pérdida de fuerza",
                "perdida de fuerza",
            ),
        ),
        (
            "Dermatología",
            (
                "lunar",
                "piel",
                "erupción",
                "erupcion",
                "ampolla",
                "verruga",
                "melanoma",
                "dermatitis",
                "acné",
                "acne",
                "lesión cutánea",
                "lesion cutanea",
                "mancha",
                "prurito",
                "eccema",
                "psoriasis",
                "urticaria",
            ),
        ),
        (
            "Gastroenterología",
            (
                "abdominal",
                "tragar",
                "disfagia",
                "vómito",
                "vomito",
                "estómago",
                "estomago",
                "reflujo",
                "digestivo",
                "melena",
                "hematemesis",
                "diarrea",
                "colon",
                "hepátic",
                "hepatic",
                "gastritis",
                "náusea",
                "nausea",
                "deposiciones",
                "sangre en las heces",
            ),
        ),
        (
            "Salud mental",
            (
                "suicid",
                "autolesi",
                "hacerse daño",
                "hacerse dano",
                "depresi",
                "ansiedad",
                "estrés",
                "estres",
                "pánico",
                "panico",
                "psiqui",
                "psicol",
                "insomnio",
                "ánimo",
                "animo",
                "alucinaci",
            ),
        ),
    )

    _URGENT_KEYWORDS: ClassVar[tuple[str, ...]] = (
        "dolor de pecho",
        "dolor torácico",
        "dolor toracico",
        "opresivo",
        "desmayo",
        "síncope",
        "sincope",
        "sangrado digestivo",
        "vómitos con sangre",
        "vomitos con sangre",
        "hematemesis",
        "melena",
        "pérdida de fuerza",
        "perdida de fuerza",
        "esfínteres",
        "esfinteres",
        "fractura expuesta",
        "suicidio",
        "suicida",
        "ampollas en mucosas",
        "hemorragia",
    )

    _PREFERENT_KEYWORDS: ClassVar[tuple[str, ...]] = (
        "persistente",
        "no mejora",
        "lunar que cambia",
        "baja de peso",
        "dificultad progresiva para tragar",
        "para tragar",
        "hipertensión sin control",
        "hipertension sin control",
        "mal controlada",
        "sin control",
        "progresiva",
        "empeora",
        "intenso",
    )

    def classify(
        self,
        clean_text: str,
        edad_rango: str | None = None,
    ) -> ModelPrediction:
        lower = clean_text.lower()

        especialidad: Especialidad = "Otra"
        spec_match: str | None = None
        for spec, keywords in self._SPECIALTY_KEYWORDS:
            for kw in keywords:
                if kw in lower:
                    especialidad = spec
                    spec_match = kw
                    break
            if spec_match:
                break

        urgencia: Urgencia = "Regular"
        urg_match: str | None = None
        confianza = 0.72
        for kw in self._URGENT_KEYWORDS:
            if kw in lower:
                urgencia = "Urgente"
                urg_match = kw
                confianza = 0.78
                break
        if urg_match is None:
            for kw in self._PREFERENT_KEYWORDS:
                if kw in lower:
                    urgencia = "Preferente"
                    urg_match = kw
                    confianza = 0.74
                    break

        cited = urg_match or spec_match or self._extract_snippet(clean_text)
        explicacion = (
            f"Regla por palabras clave: se menciona '{cited}' en la derivación."
        )
        words = explicacion.split()
        if len(words) > 30:
            explicacion = " ".join(words[:30]).rstrip(",;:") + "."

        return ModelPrediction(
            especialidad=especialidad,
            urgencia=urgencia,
            explicacion=explicacion,
            confianza=confianza,
        )

    @staticmethod
    def _extract_snippet(text: str) -> str:
        clean = re.sub(r"\s+", " ", text).strip()
        return " ".join(clean.split()[:6]) or "sin antecedente"
