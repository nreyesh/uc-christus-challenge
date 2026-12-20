import csv
import re
from pathlib import Path

from triage_ai.config import Settings
from triage_ai.domain.schemas import AuditEntry, ReferralRecord
from triage_ai.privacy.anonymizer import RegexAnonymizer

DATASET_PATH = Path("problema-6/06_derivaciones/derivaciones.csv")
ENV_EXAMPLE_PATH = Path(".env.example")


def test_domain_models_and_config_sync() -> None:
    record = ReferralRecord(
        derivacion_id="DER-001",
        texto="Control general",
        edad_rango="40-64",
    )
    assert record.derivacion_id == "DER-001"
    assert record.edad_rango == "40-64"

    audit = AuditEntry(
        derivacion_id="DER-001",
        provider_used="rules",
        redacted_counts={"email": 1, "rut": 0, "phone": 0},
    )
    assert audit.provider_used == "rules"
    assert audit.guardrail_triggered is False
    assert audit.estimated_cost_usd is None

    # Parse .env.example and verify defaults match Settings defaults (ignoring local .env)
    env_defaults: dict[str, str] = {}
    for line in ENV_EXAMPLE_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env_defaults[k.strip()] = v.strip()

    settings = Settings(_env_file=None)
    assert env_defaults["OLLAMA_BASE_URL"] == settings.ollama_base_url
    assert env_defaults["OLLAMA_MODEL"] == settings.ollama_model
    assert float(env_defaults["LLM_TIMEOUT_SECONDS"]) == settings.llm_timeout_seconds
    assert float(env_defaults["CONFIDENCE_THRESHOLD"]) == settings.confidence_threshold


def test_ca2_anonymizer_redacts_all_pii_in_dataset_preserving_names() -> None:
    anonymizer = RegexAnonymizer()
    with DATASET_PATH.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    assert len(rows) == 120

    redacted_rows = 0
    for row in rows:
        result = anonymizer.anonymize(row["texto"])
        if result.total_redacted > 0:
            redacted_rows += 1

        # No email, RUT (even invalid check digit), or phone may survive
        assert not anonymizer.contains_pii(result.clean_text), (
            f"PII survived in {row['derivacion_id']}: {result.clean_text}"
        )
        assert "@" not in result.clean_text, f"Email survived in {row['derivacion_id']}"
        assert not re.search(
            r"\b\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]\b", result.clean_text
        ), f"RUT survived in {row['derivacion_id']}: {result.clean_text}"
        assert not re.search(r"\+?56\s*9\s*\d{4}\s*\d{4}", result.clean_text), (
            f"Phone survived in {row['derivacion_id']}: {result.clean_text}"
        )
        assert not re.search(r"\d{5,}", result.clean_text), (
            f"Suspicious long number survived in {row['derivacion_id']}: {result.clean_text}"
        )

    # Dataset has 10 rows with injected PII (phone, email, or RUT)
    assert redacted_rows == 10

    # Proper names are intentionally preserved (project decision)
    sample = "Paciente María González, RUT 12.345.678-9, correo maria@ejemplo.cl, fono +56 9 1234 5678."
    res = anonymizer.anonymize(sample)
    assert "María González" in res.clean_text
    assert "[RUT]" in res.clean_text
    assert "[EMAIL]" in res.clean_text
    assert "[TELEFONO]" in res.clean_text
    assert res.redacted_counts == {"email": 1, "rut": 1, "phone": 1}
