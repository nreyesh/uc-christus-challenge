from typing import Protocol

from triage_ai.domain.schemas import AnonymizedText, ModelPrediction


class AnonymizerPort(Protocol):
    """Contrato para cualquier motor de ocultamiento de PII."""

    def anonymize(self, raw_text: str) -> AnonymizedText: ...


class ClassifierPort(Protocol):
    """Contrato común para Ollama y el clasificador de respaldo."""

    @property
    def provider_name(self) -> str: ...

    def classify(
        self,
        clean_text: str,
        edad_rango: str | None = None,
    ) -> ModelPrediction: ...
