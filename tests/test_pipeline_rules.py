import csv
import json
from pathlib import Path

from triage_ai.cli import main
from triage_ai.domain.schemas import ModelPrediction, ReferralRecord
from triage_ai.pipeline.runner import TriagePipeline
from triage_ai.privacy.anonymizer import RegexAnonymizer

ALLOWED_SPECIALTIES = {
    "Cardiología",
    "Traumatología",
    "Dermatología",
    "Gastroenterología",
    "Salud mental",
    "Otra",
}
ALLOWED_URGENCIES = {"Urgente", "Preferente", "Regular", "Revisión humana"}
EXPECTED_COLUMNS = [
    "derivacion_id",
    "especialidad",
    "urgencia",
    "explicacion",
    "confianza",
]


class _SpyClassifier:
    provider_name = "spy"

    def __init__(self) -> None:
        self.received_texts: list[str] = []
        self.received_ages: list[str | None] = []

    def classify(
        self, clean_text: str, edad_rango: str | None = None
    ) -> ModelPrediction:
        self.received_texts.append(clean_text)
        self.received_ages.append(edad_rango)
        return ModelPrediction(
            especialidad="Otra",
            urgencia="Regular",
            explicacion="Control de rutina según texto reportado.",
            confianza=0.85,
        )


def test_pipeline_anonymizes_before_classifier() -> None:
    spy = _SpyClassifier()
    pipeline = TriagePipeline(anonymizer=RegexAnonymizer(), classifier=spy)
    record = ReferralRecord(
        derivacion_id="DER-999",
        texto="Contacto +56 9 8765 4321, correo test@ejemplo.cl, RUT 11.222.333-4. Control general.",
        edad_rango="40-64",
    )

    _, audit = pipeline.process_record(record)

    assert len(spy.received_texts) == 1
    sent = spy.received_texts[0]
    assert "8765" not in sent
    assert "test@ejemplo.cl" not in sent
    assert "11.222.333-4" not in sent
    assert "[TELEFONO]" in sent and "[EMAIL]" in sent and "[RUT]" in sent
    assert spy.received_ages == ["40-64"]
    assert audit.provider_used == "spy"
    assert audit.redacted_counts == {"email": 1, "rut": 1, "phone": 1}


def test_cli_run_rules_end_to_end(tmp_path: Path) -> None:
    output_csv = tmp_path / "salida.csv"
    audit_json = tmp_path / "audit.json"

    exit_code = main(
        [
            "run",
            "--input",
            "problema-6/06_derivaciones/derivaciones.csv",
            "--output",
            str(output_csv),
            "--provider",
            "rules",
            "--audit-out",
            str(audit_json),
        ]
    )

    assert exit_code == 0
    assert output_csv.exists()
    assert audit_json.exists()

    with output_csv.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == EXPECTED_COLUMNS
        rows = list(reader)

    assert len(rows) == 120
    for row in rows:
        assert row["especialidad"] in ALLOWED_SPECIALTIES
        assert row["urgencia"] in ALLOWED_URGENCIES
        conf = float(row["confianza"])
        assert 0.0 <= conf <= 1.0
        assert row["explicacion"].strip() != ""

    audit_data = json.loads(audit_json.read_text(encoding="utf-8"))
    assert len(audit_data) == 120
    assert all(entry["provider_used"] == "rules" for entry in audit_data)
    assert sum(1 for e in audit_data if sum(e["redacted_counts"].values()) > 0) == 10
