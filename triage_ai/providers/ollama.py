from typing import Any

import ollama

from triage_ai.domain.schemas import (
    ModelPrediction,
    estimate_cost_usd,
    estimate_tokens,
)
from triage_ai.providers.prompts import SYSTEM_PROMPT, build_user_prompt


class OllamaProvider:
    """Clasificador local vía Ollama con salida estructurada y estimación de tokens/costo."""

    provider_name = "ollama"

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "qwen3.5:4b",
        timeout_seconds: float = 30.0,
        client: Any | None = None,
    ) -> None:
        self._model = model
        self._client = (
            client
            if client is not None
            else ollama.Client(host=base_url, timeout=timeout_seconds)
        )
        self.last_input_tokens: int = 0
        self.last_output_tokens: int = 0
        self.last_estimated_cost_usd: float | None = None

    def classify(
        self,
        clean_text: str,
        edad_rango: str | None = None,
    ) -> ModelPrediction:
        user_prompt = build_user_prompt(clean_text, edad_rango=edad_rango)
        response = self._client.chat(
            model=self._model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            format=ModelPrediction.model_json_schema(),
            think=False,
            options={"temperature": 0, "num_predict": 2048},
        )
        content = self._extract_content(response)
        if not content:
            raise ValueError("Ollama devolvió una respuesta vacía.")

        in_tok = self._extract_int(response, "prompt_eval_count") or estimate_tokens(
            f"{SYSTEM_PROMPT}\n{user_prompt}"
        )
        out_tok = self._extract_int(response, "eval_count") or estimate_tokens(content)
        self.last_input_tokens = in_tok
        self.last_output_tokens = out_tok
        self.last_estimated_cost_usd = estimate_cost_usd(in_tok, out_tok)

        return ModelPrediction.model_validate_json(content)

    @staticmethod
    def _extract_content(response: Any) -> str:
        if isinstance(response, dict):
            message = response.get("message") or {}
            return str(message.get("content") or "")
        message = getattr(response, "message", None)
        return str(getattr(message, "content", "") or "")

    @staticmethod
    def _extract_int(response: Any, field: str) -> int:
        val = (
            response.get(field)
            if isinstance(response, dict)
            else getattr(response, field, None)
        )
        return int(val) if isinstance(val, int) and val > 0 else 0
