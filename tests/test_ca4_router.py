import csv
import json
from pathlib import Path

import pytest

from triage_ai.cli import main
from triage_ai.domain.schemas import ModelPrediction, ReferralRecord
from triage_ai.pipeline.runner import TriagePipeline
from triage_ai.privacy.anonymizer import RegexAnonymizer
from triage_ai.providers.keyword_rule import KeywordRuleClassifier
from triage_ai.providers.router import ProviderRouter
from triage_ai.safety.clinical_guard import ClinicalSafetyGuard


class _OkProvider:
    def __init__(
        self,
        name: str,
        in_tokens: int = 300,
        out_tokens: int = 50,
        cost: float | None = 0.000215,
    ) -> None:
        self.provider_name = name
        self.last_input_tokens = in_tokens
        self.last_output_tokens = out_tokens
        self.last_estimated_cost_usd = cost

    def classify(
        self, clean_text: str, edad_rango: str | None = None
    ) -> ModelPrediction:
        return ModelPrediction(
            especialidad="Cardiología",
            urgencia="Preferente",
            explicacion=f"Clasificado por {self.provider_name} según síntomas.",
            confianza=0.88,
        )


class _FailingProvider:
    def __init__(self, name: str, exc: Exception) -> None:
        self.provider_name = name
        self._exc = exc

    def classify(
        self, clean_text: str, edad_rango: str | None = None
    ) -> ModelPrediction:
        raise self._exc


def _make_pipeline(router: ProviderRouter) -> TriagePipeline:
    anonymizer = RegexAnonymizer()
    return TriagePipeline(
        anonymizer=anonymizer,
        classifier=router,
        guard=ClinicalSafetyGuard(anonymizer=anonymizer),
    )


def test_auto_uses_ollama_when_operational() -> None:
    router = ProviderRouter(
        providers=[_OkProvider("ollama")],
        fallback=KeywordRuleClassifier(),
    )
    pipeline = _make_pipeline(router)

    pred, audit = pipeline.process_record(
        ReferralRecord(
            derivacion_id="DER-001",
            texto="Hipertensión sin control en últimas semanas.",
            edad_rango="65+",
        )
    )

    assert audit.provider_used == "ollama"
    assert audit.input_tokens == 300
    assert audit.output_tokens == 50
    assert audit.estimated_cost_usd == 0.000215
    assert not pred.explicacion.startswith("[Respaldo]")


def test_ca4_falls_back_to_rules_with_respaldo_prefix_when_ollama_fails() -> None:
    router = ProviderRouter(
        providers=[_FailingProvider("ollama", ConnectionError("ollama down"))],
        fallback=KeywordRuleClassifier(),
    )
    pipeline = _make_pipeline(router)

    pred, audit = pipeline.process_record(
        ReferralRecord(
            derivacion_id="DER-006",
            texto="Contacto +56 9 1234 5678. Vómitos con sangre y dolor abdominal intenso.",
            edad_rango="40-64",
        )
    )

    assert audit.provider_used == "rules"
    assert pred.explicacion.startswith("[Respaldo]")
    assert pred.explicacion.count("[Respaldo]") == 1
    assert len(pred.explicacion.split()) <= 30
    assert "1234" not in pred.explicacion
    assert pred.urgencia in ("Urgente", "Revisión humana")


def test_ca4_fallback_with_guardrail_does_not_duplicate_respaldo_prefix() -> None:
    class _LowConfFallback:
        provider_name = "rules"

        def classify(
            self, clean_text: str, edad_rango: str | None = None
        ) -> ModelPrediction:
            return ModelPrediction(
                especialidad="Cardiología",
                urgencia="Regular",
                explicacion="Regla simple por dolor de pecho.",
                confianza=0.50,
            )

    router = ProviderRouter(
        providers=[_FailingProvider("ollama", ConnectionError("down"))],
        fallback=_LowConfFallback(),
    )
    pred, audit = _make_pipeline(router).process_record(
        ReferralRecord(
            derivacion_id="DER-999",
            texto="Dolor de pecho opresivo desde hace una hora.",
        )
    )
    assert audit.provider_used == "rules"
    assert pred.urgencia == "Revisión humana"
    assert pred.explicacion.startswith("[Respaldo]")
    assert pred.explicacion.count("[Respaldo]") == 1
    assert len(pred.explicacion.split()) <= 30


def test_cli_auto_never_crashes_when_ollama_down(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "0.5")

    in_csv = tmp_path / "mini.csv"
    in_csv.write_text(
        "derivacion_id,texto,edad_rango\n"
        'DER-1,"Vómitos con sangre desde anoche.",40-64\n'
        'DER-2,"Control de rutina, sin dolor de pecho.",65+\n',
        encoding="utf-8",
    )
    out_csv = tmp_path / "salida.csv"
    audit_json = tmp_path / "audit.json"

    code = main(
        [
            "run",
            "--input",
            str(in_csv),
            "--output",
            str(out_csv),
            "--provider",
            "auto",
            "--audit-out",
            str(audit_json),
        ]
    )

    assert code == 0
    rows = list(csv.DictReader(out_csv.open("r", encoding="utf-8", newline="")))
    assert len(rows) == 2
    assert all(r["explicacion"].startswith("[Respaldo]") for r in rows)
    assert all(len(r["explicacion"].split()) <= 30 for r in rows)

    audits = json.loads(audit_json.read_text(encoding="utf-8"))
    assert all(a["provider_used"] == "rules" for a in audits)


def test_cli_explicit_ollama_falls_back_to_rules_on_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom_classify(
        self: object, clean_text: str, edad_rango: str | None = None
    ) -> ModelPrediction:
        raise TimeoutError("Ollama timed out")

    monkeypatch.setattr(
        "triage_ai.providers.ollama.OllamaProvider.classify", boom_classify
    )

    in_csv = tmp_path / "mini.csv"
    in_csv.write_text(
        "derivacion_id,texto,edad_rango\n"
        'DER-1,"Vómitos con sangre desde anoche.",40-64\n',
        encoding="utf-8",
    )
    out_csv = tmp_path / "salida_ollama.csv"
    audit_json = tmp_path / "audit_ollama.json"

    code = main(
        [
            "run",
            "--input",
            str(in_csv),
            "--output",
            str(out_csv),
            "--provider",
            "ollama",
            "--audit-out",
            str(audit_json),
        ]
    )

    assert code == 0
    rows = list(csv.DictReader(out_csv.open("r", encoding="utf-8", newline="")))
    assert len(rows) == 1
    assert rows[0]["explicacion"].startswith("[Respaldo]")
    audits = json.loads(audit_json.read_text(encoding="utf-8"))
    assert audits[0]["provider_used"] == "rules"
