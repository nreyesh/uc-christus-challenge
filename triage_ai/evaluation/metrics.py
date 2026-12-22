import csv
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, Field

from triage_ai.domain.schemas import estimate_cost_usd

URGENCY_ROW_ORDER: tuple[str, ...] = ("Urgente", "Preferente", "Regular")
URGENCY_COL_ORDER: tuple[str, ...] = (
    "Urgente",
    "Preferente",
    "Regular",
    "Revisión humana",
)
SPECIALTY_ORDER: tuple[str, ...] = (
    "Cardiología",
    "Traumatología",
    "Dermatología",
    "Gastroenterología",
    "Salud mental",
    "Otra",
)


class ConfusionMatrix(BaseModel):
    row_labels: list[str]
    col_labels: list[str]
    counts: dict[str, dict[str, int]]
    row_totals: dict[str, int]
    col_totals: dict[str, int]
    total: int


class EvaluationReport(BaseModel):
    total: int
    urgent_total: int
    critical_errors: int
    safe_urgent_recall: float
    specialty_macro_precision: float
    specialty_macro_recall: float
    specialty_macro_f1: float
    urgency_macro_precision: float
    urgency_macro_recall: float
    urgency_macro_f1: float
    human_review_rate: float
    urgency_matrix: ConfusionMatrix
    specialty_matrix: ConfusionMatrix
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    estimated_total_cost_usd: float = 0.0
    errors: list[dict[str, str]] = Field(default_factory=list)


def _build_confusion_matrix(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    row_order: Sequence[str],
    col_order: Sequence[str],
) -> ConfusionMatrix:
    extra_rows = sorted(set(y_true) - set(row_order))
    extra_cols = sorted(set(y_pred) - set(col_order))
    rows = [*row_order, *extra_rows]
    cols = [*col_order, *extra_cols]

    counts: dict[str, dict[str, int]] = {r: {c: 0 for c in cols} for r in rows}
    for t, p in zip(y_true, y_pred, strict=True):
        counts[t][p] += 1

    row_totals = {r: sum(counts[r].values()) for r in rows}
    col_totals = {c: sum(counts[r][c] for r in rows) for c in cols}
    return ConfusionMatrix(
        row_labels=rows,
        col_labels=cols,
        counts=counts,
        row_totals=row_totals,
        col_totals=col_totals,
        total=len(y_true),
    )


def format_confusion_matrix(title: str, matrix: ConfusionMatrix) -> str:
    header = "| Real \\ Predicho | " + " | ".join(matrix.col_labels) + " | **Total** |"
    sep = "| :--- | " + " | ".join(":---:" for _ in matrix.col_labels) + " | :---: |"
    lines = [f"### {title}", "", header, sep]
    for r in matrix.row_labels:
        cells = " | ".join(str(matrix.counts[r][c]) for c in matrix.col_labels)
        lines.append(f"| {r} | {cells} | **{matrix.row_totals[r]}** |")
    col_sums = " | ".join(f"**{matrix.col_totals[c]}**" for c in matrix.col_labels)
    lines.append(f"| **Total** | {col_sums} | **{matrix.total}** |")
    return "\n".join(lines)


def _macro_prf(y_true: list[str], y_pred: list[str]) -> tuple[float, float, float]:
    classes = sorted(set(y_true))
    if not classes:
        return 0.0, 0.0, 0.0
    precisions: list[float] = []
    recalls: list[float] = []
    f1_scores: list[float] = []
    for cls in classes:
        tp = sum(
            1 for t, p in zip(y_true, y_pred, strict=True) if t == cls and p == cls
        )
        fp = sum(
            1 for t, p in zip(y_true, y_pred, strict=True) if t != cls and p == cls
        )
        fn = sum(
            1 for t, p in zip(y_true, y_pred, strict=True) if t == cls and p != cls
        )
        precisions.append((tp / (tp + fp)) if (tp + fp) > 0 else 0.0)
        recalls.append((tp / (tp + fn)) if (tp + fn) > 0 else 0.0)
        denom = 2 * tp + fp + fn
        f1_scores.append((2 * tp / denom) if denom > 0 else 0.0)
    n = len(classes)
    return sum(precisions) / n, sum(recalls) / n, sum(f1_scores) / n


def load_labels(path: Path) -> dict[str, tuple[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return {
            row["derivacion_id"].strip(): (
                row["especialidad"].strip(),
                row["urgencia"].strip(),
            )
            for row in csv.DictReader(f)
        }


def load_predictions_csv(path: Path) -> dict[str, tuple[str, str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return {
            row["derivacion_id"].strip(): (
                row["especialidad"].strip(),
                row["urgencia"].strip(),
                row["explicacion"].strip(),
            )
            for row in csv.DictReader(f)
        }


def evaluate_predictions(
    labels: dict[str, tuple[str, str]],
    predictions: dict[str, tuple[str, str, str]],
    token_usage: dict[str, tuple[int, int]] | None = None,
) -> EvaluationReport:
    ids = [did for did in labels if did in predictions]
    if not ids:
        raise ValueError(
            "No hay derivacion_id coincidentes entre etiquetas y predicciones."
        )

    spec_true = [labels[did][0] for did in ids]
    spec_pred = [predictions[did][0] for did in ids]
    urg_true = [labels[did][1] for did in ids]
    urg_pred = [predictions[did][1] for did in ids]

    total = len(ids)
    urgent_ids = [did for did in ids if labels[did][1] == "Urgente"]
    urgent_total = len(urgent_ids)
    critical_errors = sum(1 for did in urgent_ids if predictions[did][1] == "Regular")
    safe_urgent = sum(
        1 for did in urgent_ids if predictions[did][1] in ("Urgente", "Revisión humana")
    )
    safe_urgent_recall = (safe_urgent / urgent_total) if urgent_total > 0 else 1.0

    spec_prec, spec_rec, spec_f1 = _macro_prf(spec_true, spec_pred)
    urg_prec, urg_rec, urg_f1 = _macro_prf(urg_true, urg_pred)
    human_review_rate = sum(1 for p in urg_pred if p == "Revisión humana") / total

    errors: list[dict[str, str]] = []
    for did in ids:
        exp_spec, exp_urg = labels[did]
        pred_spec, pred_urg, expl = predictions[did]
        if exp_spec == pred_spec and exp_urg == pred_urg:
            continue
        if exp_urg == "Urgente" and pred_urg == "Regular":
            err_type = "critical_urgent_as_regular"
        elif exp_urg != pred_urg and exp_spec != pred_spec:
            err_type = "specialty_and_urgency"
        elif exp_urg != pred_urg:
            err_type = "urgency"
        else:
            err_type = "specialty"
        errors.append(
            {
                "derivacion_id": did,
                "error_type": err_type,
                "expected_especialidad": exp_spec,
                "predicted_especialidad": pred_spec,
                "expected_urgencia": exp_urg,
                "predicted_urgencia": pred_urg,
                "explicacion": expl,
            }
        )

    # Put critical errors first so audit focuses on highest clinical risk
    errors.sort(
        key=lambda e: (
            e["error_type"] != "critical_urgent_as_regular",
            e["derivacion_id"],
        )
    )

    urgency_matrix = _build_confusion_matrix(
        urg_true, urg_pred, URGENCY_ROW_ORDER, URGENCY_COL_ORDER
    )
    specialty_matrix = _build_confusion_matrix(
        spec_true, spec_pred, SPECIALTY_ORDER, SPECIALTY_ORDER
    )

    total_in = sum(token_usage.get(did, (0, 0))[0] for did in ids) if token_usage else 0
    total_out = (
        sum(token_usage.get(did, (0, 0))[1] for did in ids) if token_usage else 0
    )
    total_cost = estimate_cost_usd(total_in, total_out)

    return EvaluationReport(
        total=total,
        urgent_total=urgent_total,
        critical_errors=critical_errors,
        safe_urgent_recall=safe_urgent_recall,
        specialty_macro_precision=spec_prec,
        specialty_macro_recall=spec_rec,
        specialty_macro_f1=spec_f1,
        urgency_macro_precision=urg_prec,
        urgency_macro_recall=urg_rec,
        urgency_macro_f1=urg_f1,
        human_review_rate=human_review_rate,
        urgency_matrix=urgency_matrix,
        specialty_matrix=specialty_matrix,
        total_input_tokens=total_in,
        total_output_tokens=total_out,
        estimated_total_cost_usd=total_cost,
        errors=errors,
    )


def format_comparison_report(
    ai_report: EvaluationReport,
    rules_report: EvaluationReport,
    max_errors: int | None = None,
) -> str:
    shown = ai_report.errors if max_errors is None else ai_report.errors[:max_errors]
    lines = [
        f"Evaluación sobre {ai_report.total} derivaciones etiquetadas ({ai_report.urgent_total} Urgentes)",
        "",
        "| Métrica | Componente IA | Regla simple |",
        "| :--- | :---: | :---: |",
        f"| Errores críticos (Urgente -> Regular) | {ai_report.critical_errors} | {rules_report.critical_errors} |",
        f"| Recall seguro de Urgentes (Urgente o Revisión humana) | {ai_report.safe_urgent_recall:.1%} | {rules_report.safe_urgent_recall:.1%} |",
        f"| Especialidad Precision (Macro) | {ai_report.specialty_macro_precision:.1%} | {rules_report.specialty_macro_precision:.1%} |",
        f"| Especialidad Recall (Macro) | {ai_report.specialty_macro_recall:.1%} | {rules_report.specialty_macro_recall:.1%} |",
        f"| Especialidad Macro-F1 | {ai_report.specialty_macro_f1:.3f} | {rules_report.specialty_macro_f1:.3f} |",
        f"| Urgencia Precision (Macro) | {ai_report.urgency_macro_precision:.1%} | {rules_report.urgency_macro_precision:.1%} |",
        f"| Urgencia Recall (Macro) | {ai_report.urgency_macro_recall:.1%} | {rules_report.urgency_macro_recall:.1%} |",
        f"| Urgencia Macro-F1 | {ai_report.urgency_macro_f1:.3f} | {rules_report.urgency_macro_f1:.3f} |",
        f"| Tasa Revisión humana | {ai_report.human_review_rate:.1%} | {rules_report.human_review_rate:.1%} |",
        f"| Tokens de entrada totales | {ai_report.total_input_tokens} | {rules_report.total_input_tokens} |",
        f"| Tokens de salida totales | {ai_report.total_output_tokens} | {rules_report.total_output_tokens} |",
        f"| Costo estimado total (USD) | ${ai_report.estimated_total_cost_usd:.6f} | ${rules_report.estimated_total_cost_usd:.6f} |",
        f"| Costo estimado por derivación (USD) | ${(ai_report.estimated_total_cost_usd / ai_report.total):.6f} | ${(rules_report.estimated_total_cost_usd / rules_report.total):.6f} |",
        "",
        format_confusion_matrix(
            "Matriz de confusión — Urgencia (Componente IA)",
            ai_report.urgency_matrix,
        ),
        "",
        format_confusion_matrix(
            "Matriz de confusión — Especialidad (Componente IA)",
            ai_report.specialty_matrix,
        ),
        "",
        format_confusion_matrix(
            "Matriz de confusión — Urgencia (Regla simple)",
            rules_report.urgency_matrix,
        ),
        "",
        format_confusion_matrix(
            "Matriz de confusión — Especialidad (Regla simple)",
            rules_report.specialty_matrix,
        ),
        "",
        f"Errores del componente evaluado ({len(ai_report.errors)} total):",
    ]
    for err in shown:
        lines.append(
            f"- {err['derivacion_id']} [{err['error_type']}]: "
            f"esperado=({err['expected_especialidad']}, {err['expected_urgencia']}) "
            f"vs predicho=({err['predicted_especialidad']}, {err['predicted_urgencia']}) "
            f"| {err['explicacion']}"
        )
    if not ai_report.errors:
        lines.append("- Sin errores registrados.")
    return "\n".join(lines)
