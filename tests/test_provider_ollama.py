from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from triage_ai.domain.schemas import ReferralRecord
from triage_ai.pipeline.runner import TriagePipeline
from triage_ai.privacy.anonymizer import RegexAnonymizer
from triage_ai.providers.ollama import OllamaProvider
from triage_ai.providers.prompts import SYSTEM_PROMPT
from triage_ai.safety.clinical_guard import ClinicalSafetyGuard


class _FakeOllamaClient:
    def __init__(self, responses: list[object]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, object]] = []

    def chat(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_ollama_uses_shared_prompt_anonymized_text_and_guardrails() -> None:
    payload = (
        '{"especialidad":"Gastroenterología","urgencia":"Preferente",'
        '"explicacion":"Dificultad progresiva para tragar alimentos sólidos.","confianza":0.86}'
    )
    fake_client = _FakeOllamaClient(
        [
            SimpleNamespace(
                message=SimpleNamespace(content=payload),
                prompt_eval_count=320,
                eval_count=48,
            )
        ]
    )
    provider = OllamaProvider(
        base_url="http://localhost:11434",
        model="qwen3.5:4b",
        timeout_seconds=15.0,
        client=fake_client,
    )
    anonymizer = RegexAnonymizer()
    pipeline = TriagePipeline(
        anonymizer=anonymizer,
        classifier=provider,
        guard=ClinicalSafetyGuard(anonymizer=anonymizer),
    )

    pred, audit = pipeline.process_record(
        ReferralRecord(
            derivacion_id="DER-007",
            texto="Correo test@ej.cl, fono +56 9 1234 5678. Dificultad progresiva para tragar alimentos sólidos.",
            edad_rango="18-39",
        )
    )

    assert pred.especialidad == "Gastroenterología"
    assert pred.urgencia == "Preferente"
    assert audit.provider_used == "ollama"
    assert audit.input_tokens == 320
    assert audit.output_tokens == 48
    # (320 * 0.30 + 48 * 2.50) / 1_000_000 = 0.000216
    assert audit.estimated_cost_usd == pytest.approx(0.000216)

    call = fake_client.calls[0]
    messages = call["messages"]
    assert isinstance(messages, list)
    assert messages[0]["content"] == SYSTEM_PROMPT
    assert "test@ej.cl" not in messages[1]["content"]
    assert "1234" not in messages[1]["content"]
    assert "18-39" in messages[1]["content"]
    assert isinstance(call["format"], dict)


def test_ollama_normalizes_percentage_confidence() -> None:
    payload = (
        '{"especialidad":"Cardiología","urgencia":"Regular",'
        '"explicacion":"Control de rutina sin dolor torácico.","confianza":95}'
    )
    provider = OllamaProvider(
        client=_FakeOllamaClient(
            [SimpleNamespace(message=SimpleNamespace(content=payload))]
        )
    )
    pred = provider.classify("Control de rutina sin dolor torácico.")
    assert pred.confianza == 0.95


def test_ollama_handles_invalid_json_and_connection_errors() -> None:
    bad_client = _FakeOllamaClient(
        [SimpleNamespace(message=SimpleNamespace(content="not-valid-json"))]
    )
    provider = OllamaProvider(client=bad_client)
    with pytest.raises(ValidationError):
        provider.classify("Control general.")

    down_client = _FakeOllamaClient([ConnectionError("Connection refused")])
    down_provider = OllamaProvider(client=down_client)
    with pytest.raises(ConnectionError):
        down_provider.classify("Control general.")

    timeout_client = _FakeOllamaClient([TimeoutError("Read timed out")])
    timeout_provider = OllamaProvider(client=timeout_client)
    with pytest.raises(TimeoutError):
        timeout_provider.classify("Control general.")
