from pathlib import Path

from triage_ai.domain.ports import AnonymizerPort, ClassifierPort
from triage_ai.domain.schemas import AuditEntry, ModelPrediction, ReferralRecord
from triage_ai.pipeline.csv_io import load_referrals, write_audit, write_predictions
from triage_ai.safety.clinical_guard import ClinicalSafetyGuard


class TriagePipeline:
    """Orquesta las 4 etapas: carga -> privacidad local -> clasificación + guardrails -> exportación."""

    def __init__(
        self,
        anonymizer: AnonymizerPort,
        classifier: ClassifierPort,
        guard: ClinicalSafetyGuard | None = None,
    ) -> None:
        self._anonymizer = anonymizer
        self._classifier = classifier
        self._guard = guard

    def process_record(
        self, record: ReferralRecord
    ) -> tuple[ModelPrediction, AuditEntry]:
        anon = self._anonymizer.anonymize(record.texto)
        prediction = self._classifier.classify(
            anon.clean_text, edad_rango=record.edad_rango
        )

        provider_used = getattr(
            self._classifier, "last_provider_used", self._classifier.provider_name
        )
        input_tokens = int(getattr(self._classifier, "last_input_tokens", 0))
        output_tokens = int(getattr(self._classifier, "last_output_tokens", 0))
        estimated_cost = getattr(self._classifier, "last_estimated_cost_usd", None)
        is_fallback = bool(getattr(self._classifier, "last_used_fallback", False))

        guardrail_reasons: list[str] = []
        if self._guard is not None:
            prediction, guardrail_reasons = self._guard.apply(
                anon.clean_text,
                prediction,
                is_fallback=is_fallback,
            )

        audit = AuditEntry(
            derivacion_id=record.derivacion_id,
            provider_used=provider_used,
            redacted_counts=anon.redacted_counts,
            guardrail_triggered=bool(guardrail_reasons),
            guardrail_reasons=guardrail_reasons,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=estimated_cost,
        )
        return prediction, audit

    def run_csv(
        self,
        input_path: Path,
        output_path: Path,
        audit_path: Path | None = None,
    ) -> list[AuditEntry]:
        records = load_referrals(input_path)
        predictions: list[tuple[str, ModelPrediction]] = []
        audits: list[AuditEntry] = []

        for record in records:
            pred, audit = self.process_record(record)
            predictions.append((record.derivacion_id, pred))
            audits.append(audit)

        write_predictions(output_path, predictions)
        if audit_path is not None:
            write_audit(audit_path, audits)

        return audits
