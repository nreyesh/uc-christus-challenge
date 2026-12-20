import csv
import json
from pathlib import Path

from triage_ai.domain.schemas import AuditEntry, ModelPrediction, ReferralRecord

OUTPUT_COLUMNS = (
    "derivacion_id",
    "especialidad",
    "urgencia",
    "explicacion",
    "confianza",
)


def load_referrals(path: Path) -> list[ReferralRecord]:
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return [
            ReferralRecord(
                derivacion_id=row["derivacion_id"].strip(),
                texto=row["texto"],
                edad_rango=(row.get("edad_rango") or "").strip() or None,
            )
            for row in reader
        ]


def write_predictions(path: Path, rows: list[tuple[str, ModelPrediction]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        for derivacion_id, pred in rows:
            writer.writerow(
                {
                    "derivacion_id": derivacion_id,
                    "especialidad": pred.especialidad,
                    "urgencia": pred.urgencia,
                    "explicacion": pred.explicacion,
                    "confianza": f"{pred.confianza:.4f}",
                }
            )


def write_audit(path: Path, entries: list[AuditEntry]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [entry.model_dump() for entry in entries]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
