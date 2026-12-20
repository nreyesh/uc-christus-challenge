import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from triage_ai.config import Settings
from triage_ai.domain.ports import ClassifierPort
from triage_ai.domain.schemas import estimate_tokens
from triage_ai.evaluation.metrics import (
    evaluate_predictions,
    format_comparison_report,
    load_labels,
    load_predictions_csv,
)
from triage_ai.pipeline.csv_io import load_referrals
from triage_ai.pipeline.runner import TriagePipeline
from triage_ai.privacy.anonymizer import RegexAnonymizer
from triage_ai.providers.keyword_rule import KeywordRuleClassifier
from triage_ai.providers.ollama import OllamaProvider
from triage_ai.providers.prompts import SYSTEM_PROMPT, build_user_prompt
from triage_ai.providers.router import ProviderRouter
from triage_ai.safety.clinical_guard import ClinicalSafetyGuard


def _build_classifier(provider: str, settings: Settings) -> ClassifierPort:
    rules = KeywordRuleClassifier()
    if provider == "rules":
        return rules
    if provider in ("auto", "ollama"):
        ollama_provider = OllamaProvider(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            timeout_seconds=settings.llm_timeout_seconds,
        )
        return ProviderRouter(providers=[ollama_provider], fallback=rules)
    raise ValueError(f"Proveedor desconocido: {provider}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="triage-ai",
        description="Clasificación y priorización clínica de derivaciones desde CSV.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Procesa un CSV de derivaciones.")
    run_parser.add_argument(
        "--input", required=True, type=Path, help="Ruta a derivaciones.csv"
    )
    run_parser.add_argument(
        "--output", required=True, type=Path, help="Ruta a salida.csv"
    )
    run_parser.add_argument(
        "--provider",
        choices=("auto", "ollama", "rules"),
        default="auto",
        help="Proveedor a utilizar (por defecto: auto).",
    )
    run_parser.add_argument(
        "--audit-out",
        type=Path,
        default=None,
        help="Ruta opcional para exportar trazabilidad en JSON.",
    )

    eval_parser = subparsers.add_parser(
        "evaluate",
        help="Evalúa salida.csv y la regla simple contra etiquetas.csv.",
    )
    eval_parser.add_argument(
        "--input", required=True, type=Path, help="Ruta a derivaciones.csv"
    )
    eval_parser.add_argument(
        "--labels", required=True, type=Path, help="Ruta a etiquetas.csv"
    )
    eval_parser.add_argument(
        "--predictions", required=True, type=Path, help="Ruta a salida.csv"
    )
    eval_parser.add_argument(
        "--audit",
        type=Path,
        default=None,
        help="Ruta opcional a audit.json para leer conteo real de tokens.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        settings = Settings()
        anonymizer = RegexAnonymizer()
        classifier = _build_classifier(args.provider, settings)
        guard = ClinicalSafetyGuard(
            anonymizer=anonymizer,
            confidence_threshold=settings.confidence_threshold,
        )
        pipeline = TriagePipeline(
            anonymizer=anonymizer,
            classifier=classifier,
            guard=guard,
        )
        pipeline.run_csv(
            input_path=args.input,
            output_path=args.output,
            audit_path=args.audit_out,
        )
        return 0

    if args.command == "evaluate":
        labels = load_labels(args.labels)
        ai_preds = load_predictions_csv(args.predictions)

        audit_path: Path | None = args.audit
        if audit_path is None and "salida" in args.predictions.stem:
            candidate = args.predictions.with_name(
                args.predictions.stem.replace("salida", "audit", 1) + ".json"
            )
            if candidate.exists():
                audit_path = candidate

        audit_by_id: dict[str, dict[str, object]] = {}
        if audit_path is not None and audit_path.exists():
            raw_audit = json.loads(audit_path.read_text(encoding="utf-8"))
            if isinstance(raw_audit, list):
                audit_by_id = {
                    str(item["derivacion_id"]): item
                    for item in raw_audit
                    if isinstance(item, dict) and "derivacion_id" in item
                }

        anonymizer = RegexAnonymizer()
        rules_classifier = KeywordRuleClassifier()
        records = load_referrals(args.input)
        rules_preds: dict[str, tuple[str, str, str]] = {}
        token_usage: dict[str, tuple[int, int]] = {}
        for rec in records:
            if rec.derivacion_id not in labels:
                continue
            anon = anonymizer.anonymize(rec.texto)
            pred = rules_classifier.classify(anon.clean_text, edad_rango=rec.edad_rango)
            rules_preds[rec.derivacion_id] = (
                pred.especialidad,
                pred.urgencia,
                pred.explicacion,
            )

            if rec.derivacion_id not in ai_preds:
                continue
            entry = audit_by_id.get(rec.derivacion_id)
            ai_spec, ai_urg, ai_expl = ai_preds[rec.derivacion_id]
            if (entry and entry.get("provider_used") == "rules") or (
                not entry
                and ai_expl.startswith(("Regla por palabras clave:", "[Respaldo]"))
            ):
                token_usage[rec.derivacion_id] = (0, 0)
            elif entry and int(entry.get("input_tokens") or 0) > 0:  # type: ignore[call-overload]
                token_usage[rec.derivacion_id] = (
                    int(entry.get("input_tokens") or 0),  # type: ignore[call-overload]
                    int(entry.get("output_tokens") or 0),  # type: ignore[call-overload]
                )
            else:
                user_prompt = build_user_prompt(
                    anon.clean_text, edad_rango=rec.edad_rango
                )
                in_tok = estimate_tokens(f"{SYSTEM_PROMPT}\n{user_prompt}")
                out_json = json.dumps(
                    {
                        "especialidad": ai_spec,
                        "urgencia": ai_urg,
                        "explicacion": ai_expl,
                        "confianza": 0.9,
                    },
                    ensure_ascii=False,
                )
                token_usage[rec.derivacion_id] = (in_tok, estimate_tokens(out_json))

        ai_report = evaluate_predictions(labels, ai_preds, token_usage=token_usage)
        rules_report = evaluate_predictions(labels, rules_preds)

        print(format_comparison_report(ai_report, rules_report))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
