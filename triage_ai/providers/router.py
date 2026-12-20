import logging
from collections.abc import Sequence

from triage_ai.domain.ports import ClassifierPort
from triage_ai.domain.schemas import ModelPrediction

logger = logging.getLogger(__name__)


class ProviderRouter:
    """Enruta hacia el proveedor IA local (Ollama) con respaldo a regla simple (CA4)."""

    provider_name = "auto"

    def __init__(
        self,
        providers: Sequence[ClassifierPort],
        fallback: ClassifierPort,
    ) -> None:
        self._providers = list(providers)
        self._fallback = fallback
        self.last_provider_used: str = fallback.provider_name
        self.last_input_tokens: int = 0
        self.last_output_tokens: int = 0
        self.last_estimated_cost_usd: float | None = None
        self.last_used_fallback: bool = False

    def classify(
        self,
        clean_text: str,
        edad_rango: str | None = None,
    ) -> ModelPrediction:
        for provider in self._providers:
            try:
                pred = provider.classify(clean_text, edad_rango=edad_rango)
                self.last_provider_used = provider.provider_name
                self.last_input_tokens = int(getattr(provider, "last_input_tokens", 0))
                self.last_output_tokens = int(
                    getattr(provider, "last_output_tokens", 0)
                )
                self.last_estimated_cost_usd = getattr(
                    provider, "last_estimated_cost_usd", None
                )
                self.last_used_fallback = False
                return pred
            except Exception as exc:  # noqa: BLE001 — CA4: cualquier fallo del proveedor IA activa el respaldo
                logger.warning(
                    "Proveedor '%s' falló (%s); conmutando al siguiente nivel.",
                    provider.provider_name,
                    exc,
                )

        pred = self._fallback.classify(clean_text, edad_rango=edad_rango)
        self.last_provider_used = self._fallback.provider_name
        self.last_input_tokens = 0
        self.last_output_tokens = 0
        self.last_estimated_cost_usd = 0.0
        self.last_used_fallback = True

        explicacion = pred.explicacion.strip()
        if not explicacion.startswith("[Respaldo]"):
            explicacion = f"[Respaldo] {explicacion}".strip()
        words = explicacion.split()
        if len(words) > 30:
            explicacion = " ".join(words[:30]).rstrip(",;:") + "."

        return pred.model_copy(update={"explicacion": explicacion})
