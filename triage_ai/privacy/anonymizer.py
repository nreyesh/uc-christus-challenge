import re

from triage_ai.domain.schemas import AnonymizedText


class RegexAnonymizer:
    """Enmascara correos, RUT y teléfonos chilenos de forma local y determinista."""

    # Correos electrónicos (se evalúa primero para no cortar números dentro del correo)
    _EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")

    # RUT con etiqueta explícita (cubre incluso casos sin guion: "RUT 12345678K")
    _CONTEXT_RUT_RE = re.compile(
        r"(?i)(\bR\.?U\.?[TN]\.?\s*[:#-]?\s*)"
        r"\d{1,2}(?:[.\s]?\d{3}){2}[\s-]?[\dkK]\b"
    )

    # RUT sin etiqueta (con puntos opcionales y guion obligatorio para evitar falsos positivos)
    _STANDALONE_RUT_RE = re.compile(r"(?<!\d)\d{1,2}(?:[.\s]?\d{3}){2}\s*-\s*[\dkK]\b")

    # Teléfonos con palabra clave previa (ej. "fono: 98765432", "cel +569...")
    _CONTEXT_PHONE_RE = re.compile(
        r"(?i)(\b(?:fono|tel[eé]fono|tel\.?|cel(?:ular)?|contacto|whatsapp|wsp)\s*[:#-]?\s*)"
        r"(?:\+?56[\s.-]?)?(?:\(?\d{1,2}\)?[\s.-]?)?\d(?:[\s.-]?\d){6,9}\b"
    )

    # Teléfonos chilenos sin etiqueta (+56..., celulares 9 XXXX XXXX, fijos (2) 2XXX XXXX)
    _STANDALONE_PHONE_RE = re.compile(
        r"(?<!\d)(?:"
        r"\+?56[\s.-]?(?:\(?0?[2-9]\)?[\s.-]?)?\d(?:[\s.-]?\d){7,8}"
        r"|(?:0?9|\(9\))[\s.-]?\d{4}[\s.-]?\d{4}"
        r"|\(?0?2\)?[\s.-]?2\d{3}[\s.-]?\d{4}"
        r")(?!\d)"
    )

    def anonymize(self, raw_text: str) -> AnonymizedText:
        text = raw_text
        counts: dict[str, int] = {"email": 0, "rut": 0, "phone": 0}

        text, n_email = self._EMAIL_RE.subn("[EMAIL]", text)
        counts["email"] += n_email

        text, n_ctx_rut = self._CONTEXT_RUT_RE.subn(r"\1[RUT]", text)
        text, n_rut = self._STANDALONE_RUT_RE.subn("[RUT]", text)
        counts["rut"] += n_ctx_rut + n_rut

        text, n_ctx_phone = self._CONTEXT_PHONE_RE.subn(r"\1[TELEFONO]", text)
        text, n_phone = self._STANDALONE_PHONE_RE.subn("[TELEFONO]", text)
        counts["phone"] += n_ctx_phone + n_phone

        return AnonymizedText(clean_text=text, redacted_counts=counts)

    def contains_pii(self, text: str) -> bool:
        """Verifica si persiste algún patrón de PII sin ocultar."""
        return self.anonymize(text).total_redacted > 0
