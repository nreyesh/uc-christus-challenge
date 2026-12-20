from triage_ai.domain.schemas import ModelPrediction, ReferralRecord
from triage_ai.pipeline.runner import TriagePipeline
from triage_ai.privacy.anonymizer import RegexAnonymizer
from triage_ai.safety.clinical_guard import ClinicalSafetyGuard


def test_low_confidence_escalates_to_human_review_with_reason() -> None:
    guard = ClinicalSafetyGuard(anonymizer=RegexAnonymizer(), confidence_threshold=0.70)
    pred = ModelPrediction(
        especialidad="Dermatología",
        urgencia="Preferente",
        explicacion="Lunar con cambios recientes.",
        confianza=0.55,
    )

    safe, reasons = guard.apply(
        "Paciente consulta por lunar con cambios recientes.", pred
    )

    assert safe.urgencia == "Revisión humana"
    assert "confianza" in safe.explicacion.lower()
    assert "low_confidence" in reasons
    assert len(safe.explicacion.split()) <= 30


def test_red_flag_overrides_regular_to_human_review() -> None:
    guard = ClinicalSafetyGuard(anonymizer=RegexAnonymizer())
    pred = ModelPrediction(
        especialidad="Cardiología",
        urgencia="Regular",
        explicacion="Consulta de control por dolor de pecho opresivo.",
        confianza=0.90,
    )

    safe, reasons = guard.apply(
        "Paciente refiere dolor de pecho opresivo con sudoración desde hace dos horas.",
        pred,
    )

    assert safe.urgencia == "Revisión humana"
    assert "alarma" in safe.explicacion.lower()
    assert any(r.startswith("red_flag:") for r in reasons)


def test_negated_symptoms_do_not_trigger_red_flags() -> None:
    guard = ClinicalSafetyGuard(anonymizer=RegexAnonymizer())

    negated_cases = [
        "Control de rutina, sin dolor de pecho ni falta de aire.",
        "Control anual de hipertensión bien controlada, sin dolor torácico ni palpitaciones.",
        "Verrugas en las manos, sin dolor ni sangrado.",
        "Estrés laboral leve; consulta por técnicas de manejo, sin ideas de hacerse daño.",
        "Niega síncope y niega hemorragia digestiva.",
    ]

    for text in negated_cases:
        assert guard.detect_red_flags(text) == [], f"False red flag in: {text}"


def test_explanation_truncation_citation_and_output_pii_shield() -> None:
    guard = ClinicalSafetyGuard(anonymizer=RegexAnonymizer(), max_words=30)
    long_text = (
        "Paciente presenta dificultad progresiva para tragar alimentos sólidos "
        "desde hace seis semanas."
    )
    # Vague explanation with leaked PII and >30 words
    pred = ModelPrediction(
        especialidad="Gastroenterología",
        urgencia="Preferente",
        explicacion=(
            "Contactar a paciente@correo.cl o +56 9 8765 4321 RUT 12.345.678-9 "
            + " ".join(["evaluación"] * 35)
        ),
        confianza=0.88,
    )

    safe, reasons = guard.apply(long_text, pred)

    assert len(safe.explicacion.split()) <= 30
    assert "paciente@correo.cl" not in safe.explicacion
    assert "8765" not in safe.explicacion
    assert "12.345.678-9" not in safe.explicacion
    assert "output_pii_redacted" in reasons
    # Grounded citation must survive even when original explanation exceeded 30 words
    assert any(
        tok in safe.explicacion.lower()
        for tok in ("dificultad", "tragar", "alimentos", "semanas")
    )

    # Vague explanation with no grounded token from source gets grounded
    vague_pred = ModelPrediction(
        especialidad="Gastroenterología",
        urgencia="Preferente",
        explicacion="Derivar pronto.",
        confianza=0.88,
    )
    grounded, _ = guard.apply(long_text, vague_pred)
    assert len(grounded.explicacion.split()) <= 30
    assert any(
        tok in grounded.explicacion.lower()
        for tok in ("dificultad", "tragar", "alimentos", "semanas")
    )


def test_pipeline_records_guardrail_activation_in_audit() -> None:
    class _RegularClassifier:
        provider_name = "mock"

        def classify(
            self, clean_text: str, edad_rango: str | None = None
        ) -> ModelPrediction:
            return ModelPrediction(
                especialidad="Gastroenterología",
                urgencia="Regular",
                explicacion="Control digestivo por vómitos con sangre.",
                confianza=0.90,
            )

    anonymizer = RegexAnonymizer()
    guard = ClinicalSafetyGuard(anonymizer=anonymizer)
    pipeline = TriagePipeline(
        anonymizer=anonymizer,
        classifier=_RegularClassifier(),
        guard=guard,
    )

    pred, audit = pipeline.process_record(
        ReferralRecord(
            derivacion_id="DER-006",
            texto="Vómitos con sangre y dolor abdominal intenso desde anoche.",
            edad_rango="40-64",
        )
    )

    assert pred.urgencia == "Revisión humana"
    assert audit.guardrail_triggered is True
    assert any(r.startswith("red_flag:") for r in audit.guardrail_reasons)
