from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

Especialidad = Literal[
    "Cardiología",
    "Traumatología",
    "Dermatología",
    "Gastroenterología",
    "Salud mental",
    "Otra",
]

Urgencia = Literal["Urgente", "Preferente", "Regular", "Revisión humana"]

# Tarifa implícita de referencia por millón de tokens (USD)
_INPUT_USD_PER_MTOK = 0.30
_OUTPUT_USD_PER_MTOK = 2.50


def estimate_tokens(text: str) -> int:
    # shortcut: ~4 chars/token cuando el proveedor no reporta conteo exacto; usar tokenizador real si se requiere facturación exacta
    return max(1, round(len(text) / 4)) if text else 0


def estimate_cost_usd(input_tokens: int, output_tokens: int) -> float:
    cost = (
        input_tokens * _INPUT_USD_PER_MTOK + output_tokens * _OUTPUT_USD_PER_MTOK
    ) / 1_000_000
    return round(cost, 8)


class ModelPrediction(BaseModel):
    """Contrato estricto que deben respetar tanto los LLM como las reglas."""

    especialidad: Especialidad = Field(
        description="Especialidad de destino dentro de la lista cerrada."
    )
    urgencia: Urgencia = Field(
        description="Nivel de prioridad clínica o 'Revisión humana' ante duda."
    )
    explicacion: str = Field(
        description="Explicación de hasta 30 palabras citando al menos un dato del texto."
    )
    confianza: float = Field(
        ge=0.0,
        le=1.0,
        description="Nivel de confianza numérico entre 0.0 y 1.0.",
    )

    @field_validator("confianza", mode="before")
    @classmethod
    def _normalize_percentage(cls, value: Any) -> Any:
        # Algunos LLM devuelven confianza en escala 0-100 (ej. 95) en vez de 0.0-1.0
        if (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and 1.0 < value <= 100.0
        ):
            return round(value / 100.0, 4)
        return value


class AnonymizedText(BaseModel):
    """Resultado de la etapa de privacidad sin retener datos personales."""

    clean_text: str
    redacted_counts: dict[str, int] = Field(default_factory=dict)

    @property
    def total_redacted(self) -> int:
        return sum(self.redacted_counts.values())


class ReferralRecord(BaseModel):
    """Derivación clínica de entrada leída desde CSV u otra fuente."""

    derivacion_id: str
    texto: str
    edad_rango: str | None = None


class AuditEntry(BaseModel):
    """Trazabilidad opcional exportada fuera de salida.csv (--audit-out)."""

    derivacion_id: str
    provider_used: str
    redacted_counts: dict[str, int] = Field(default_factory=dict)
    guardrail_triggered: bool = False
    guardrail_reasons: list[str] = Field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float | None = None
