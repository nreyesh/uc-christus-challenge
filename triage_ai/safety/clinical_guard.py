import re
from typing import ClassVar

from triage_ai.domain.ports import AnonymizerPort
from triage_ai.domain.schemas import ModelPrediction

_STOPWORDS = frozenset(
    {
        "para",
        "como",
        "desde",
        "hace",
        "tiene",
        "paciente",
        "derivación",
        "derivacion",
        "atención",
        "atencion",
        "primaria",
        "consulta",
        "evaluación",
        "evaluacion",
        "control",
        "según",
        "segun",
        "texto",
        "reportado",
        "indicación",
        "indicacion",
    }
)


class ClinicalSafetyGuard:
    """Aplica salvaguardas clínicas, de privacidad en salida y límite de palabras."""

    _RED_FLAG_PATTERNS: ClassVar[tuple[re.Pattern[str], ...]] = tuple(
        re.compile(p, re.IGNORECASE)
        for p in (
            r"\bdolor\s+(?:de\s+pecho|tor[aá]cico|precordial|opresivo)\b",
            r"\b(?:disnea|dificultad\s+respiratoria|ahogo)\b",
            r"\b(?:ideaci[oó]n\s+suicida|ideas?\s+de\s+(?:suicidio|hacerse\s+da[ñn]o)|intento\s+suicida|autolesi[oó]n|suicidio)\b",
            r"\b(?:s[ií]ncope|p[eé]rdida\s+de\s+conciencia|desmayo)\b",
            r"\b(?:hemorragia|sangrado\s+(?:digestivo|activo|abundante|masivo)|v[oó]mitos?\s+con\s+sangre|hematemesis|melena|hemoptisis)\b",
            r"\b(?:hemiparesia|disartria|focalidad\s+neurol[oó]gica|acv|ataque\s+cerebrovascular|p[eé]rdida\s+de\s+fuerza|compromiso\s+de\s+esf[ií]nteres)\b",
            r"\b(?:fractura\s+expuesta|trauma\s+grave|compromiso\s+neurovascular)\b",
            r"\b(?:erupci[oó]n\s+extensa|ampollas?\s+en\s+mucosas)\b",
            r"\b(?:infarto|angina\s+inestable|arritmia\s+grave)\b",
            r"\b(?:sospecha\s+de\s+(?:c[aá]ncer|neoplasia|melanoma|tumor)|baja\s+de\s+peso\s+inexplicada)\b",
        )
    )

    _NEGATION_RE: ClassVar[re.Pattern[str]] = re.compile(
        r"\b(?:sin|niega|no\s+(?:presenta|refiere|tiene|hay|reporta)|ausencia\s+de|descarta(?:do|da)?)\b",
        re.IGNORECASE,
    )
    _CLAUSE_BREAK_RE: ClassVar[re.Pattern[str]] = re.compile(r"[.;,\n]")
    _WORD_RE: ClassVar[re.Pattern[str]] = re.compile(r"[a-zA-ZáéíóúÁÉÍÓÚñÑüÜ]{4,}")

    def __init__(
        self,
        anonymizer: AnonymizerPort,
        confidence_threshold: float = 0.70,
        max_words: int = 30,
    ) -> None:
        self._anonymizer = anonymizer
        self._confidence_threshold = confidence_threshold
        self._max_words = max_words

    def _is_negated(self, text: str, match_start: int) -> bool:
        window_start = max(0, match_start - 45)
        prefix = text[window_start:match_start]
        # Keep only the local clause after the last sentence/clause delimiter
        parts = self._CLAUSE_BREAK_RE.split(prefix)
        local_clause = parts[-1]
        return bool(self._NEGATION_RE.search(local_clause))

    def detect_red_flags(self, clean_text: str) -> list[str]:
        matches: list[str] = []
        for pattern in self._RED_FLAG_PATTERNS:
            for found in pattern.finditer(clean_text):
                if not self._is_negated(clean_text, found.start()):
                    matches.append(found.group(0))
                    break
        return matches

    def apply(
        self,
        clean_text: str,
        prediction: ModelPrediction,
        *,
        is_fallback: bool = False,
    ) -> tuple[ModelPrediction, list[str]]:
        urgencia = prediction.urgencia
        explicacion = prediction.explicacion.strip()
        # Evitar duplicar [Respaldo] si el router ya lo antepuso antes de las notas de guardrail
        has_respaldo = is_fallback or explicacion.startswith("[Respaldo]")
        if explicacion.startswith("[Respaldo]"):
            explicacion = explicacion[len("[Respaldo]") :].strip()

        reasons: list[str] = []
        red_flags = self.detect_red_flags(clean_text)

        # 1. Nunca dejar pasar como Regular una derivación con señal de alarma no negada (CA1)
        if red_flags and urgencia == "Regular":
            urgencia = "Revisión humana"
            reasons.append(f"red_flag:{red_flags[0]}")
            flag_note = f"Señal de alarma detectada ({red_flags[0]})."
            explicacion = f"{flag_note} {explicacion}".strip()

        # 2. Derivaciones dudosas (confianza baja) pasan a Revisión humana con motivo explícito
        if prediction.confianza < self._confidence_threshold:
            if urgencia != "Revisión humana":
                urgencia = "Revisión humana"
            reasons.append("low_confidence")
            if "confianza" not in explicacion.lower():
                explicacion = (
                    f"Confianza baja ({prediction.confianza:.2f}); requiere revisión. "
                    f"{explicacion}"
                ).strip()

        # 3. Doble barrera de privacidad sobre la salida generada (CA2)
        anon_out = self._anonymizer.anonymize(explicacion)
        explicacion = " ".join(anon_out.clean_text.split())
        if anon_out.total_redacted > 0:
            reasons.append("output_pii_redacted")

        if not explicacion:
            snippet = self._extract_grounded_snippet(clean_text) or "sin detalle"
            explicacion = f"Requiere evaluación según antecedente: '{snippet}'."

        # 4. Marca de respaldo en CA4 sin alterar el esquema de 5 columnas del CSV
        if has_respaldo:
            explicacion = f"[Respaldo] {explicacion}".strip()

        # 5. Truncar a <= 30 palabras preservando la cita de al menos un dato del texto (CA3)
        needs_citation = not self._cites_source_text(clean_text, explicacion)
        citation = ""
        if needs_citation:
            snippet = self._extract_grounded_snippet(clean_text)
            if snippet:
                citation = f"Antecedente: '{snippet}'."
                reasons.append("grounded_citation_added")

        if citation:
            budget = max(1, self._max_words - len(citation.split()))
            if len(explicacion.split()) > budget:
                explicacion = self._truncate_words(explicacion, budget)
                reasons.append("explanation_truncated")
            explicacion = f"{explicacion} {citation}".strip()

        if len(explicacion.split()) > self._max_words:
            explicacion = self._truncate_words(explicacion, self._max_words)
            if "explanation_truncated" not in reasons:
                reasons.append("explanation_truncated")

        safe_prediction = ModelPrediction(
            especialidad=prediction.especialidad,
            urgencia=urgencia,
            explicacion=explicacion,
            confianza=round(prediction.confianza, 4),
        )
        return safe_prediction, reasons

    def _cites_source_text(self, clean_text: str, explicacion: str) -> bool:
        source_tokens = {
            w.lower()
            for w in self._WORD_RE.findall(clean_text)
            if w.lower() not in _STOPWORDS
        }
        if not source_tokens:
            return True
        expl_tokens = {w.lower() for w in self._WORD_RE.findall(explicacion)}
        return bool(source_tokens & expl_tokens)

    @staticmethod
    def _extract_grounded_snippet(text: str, max_words: int = 6) -> str:
        words = text.split()
        if not words:
            return ""
        # Skip boilerplate opening if present so the snippet contains clinical content
        lower_prefix = "derivación desde atención primaria."
        cleaned = text.strip()
        if cleaned.lower().startswith(lower_prefix):
            cleaned = cleaned[len(lower_prefix) :].strip()
        return " ".join(cleaned.split()[:max_words]).rstrip(",;:")

    @staticmethod
    def _truncate_words(text: str, max_words: int) -> str:
        words = text.split()
        if len(words) <= max_words:
            return text
        return " ".join(words[:max_words]).rstrip(",;:") + "."
