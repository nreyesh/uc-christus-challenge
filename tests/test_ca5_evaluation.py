from pathlib import Path

import pytest

from triage_ai.cli import main
from triage_ai.evaluation.metrics import evaluate_predictions, format_confusion_matrix


def test_evaluate_metrics_and_critical_error_detection() -> None:
    labels = {
        "DER-1": ("Cardiología", "Urgente"),
        "DER-2": ("Cardiología", "Urgente"),
        "DER-3": ("Dermatología", "Preferente"),
        "DER-4": ("Otra", "Regular"),
    }
    predictions = {
        "DER-1": ("Cardiología", "Revisión humana", "Señal de alarma detectada."),
        "DER-2": ("Cardiología", "Regular", "Control anual."),  # Critical error!
        "DER-3": ("Dermatología", "Preferente", "Lunar que cambia."),
        "DER-4": ("Traumatología", "Regular", "Molestia leve."),  # Specialty error
    }

    token_usage = {
        "DER-1": (300, 50),
        "DER-2": (300, 50),
        "DER-3": (250, 40),
        "DER-4": (250, 60),
    }
    report = evaluate_predictions(labels, predictions, token_usage=token_usage)

    assert report.total == 4
    assert report.total_input_tokens == 1100
    assert report.total_output_tokens == 200
    # (1100 * 0.30 + 200 * 2.50) / 1_000_000 = 0.00083
    assert report.estimated_total_cost_usd == pytest.approx(0.00083)
    assert report.urgent_total == 2
    assert report.critical_errors == 1
    assert report.safe_urgent_recall == pytest.approx(0.5)
    # Specialty classes in y_true: Cardiología (tp=2,fp=0,fn=0), Dermatología (tp=1,fp=0,fn=0), Otra (tp=0,fp=0,fn=1)
    assert report.specialty_macro_precision == pytest.approx(2 / 3)
    assert report.specialty_macro_recall == pytest.approx(2 / 3)
    # Urgency classes in y_true: Preferente (tp=1,fp=0,fn=0), Regular (tp=1,fp=1,fn=0), Urgente (tp=0,fp=0,fn=2)
    assert report.urgency_macro_precision == pytest.approx(0.5)
    assert report.urgency_macro_recall == pytest.approx(2 / 3)
    assert report.human_review_rate == pytest.approx(0.25)
    assert 0.0 <= report.specialty_macro_f1 <= 1.0
    assert 0.0 <= report.urgency_macro_f1 <= 1.0
    assert any(
        e["derivacion_id"] == "DER-2"
        and e["error_type"] == "critical_urgent_as_regular"
        for e in report.errors
    )

    # Urgency confusion matrix: cells + row totals + column totals + grand total
    urg_m = report.urgency_matrix
    assert urg_m.counts["Urgente"]["Regular"] == 1
    assert urg_m.counts["Urgente"]["Revisión humana"] == 1
    assert urg_m.counts["Preferente"]["Preferente"] == 1
    assert urg_m.counts["Regular"]["Regular"] == 1
    assert urg_m.row_totals == {"Urgente": 2, "Preferente": 1, "Regular": 1}
    assert urg_m.col_totals == {
        "Urgente": 0,
        "Preferente": 1,
        "Regular": 2,
        "Revisión humana": 1,
    }
    assert sum(urg_m.row_totals.values()) == 4
    assert sum(urg_m.col_totals.values()) == 4
    assert urg_m.total == 4

    # Specialty confusion matrix: row totals + column totals + grand total
    spec_m = report.specialty_matrix
    assert spec_m.counts["Cardiología"]["Cardiología"] == 2
    assert spec_m.counts["Otra"]["Traumatología"] == 1
    assert spec_m.row_totals["Cardiología"] == 2
    assert spec_m.row_totals["Otra"] == 1
    assert spec_m.col_totals["Cardiología"] == 2
    assert spec_m.col_totals["Traumatología"] == 1
    assert sum(spec_m.row_totals.values()) == 4
    assert sum(spec_m.col_totals.values()) == 4
    assert spec_m.total == 4

    rendered = format_confusion_matrix("Urgencia Test", urg_m)
    expected_header = (
        "| Real \\ Predicho | Urgente | Preferente "
        "| Regular | Revisión humana | **Total** |"
    )
    assert expected_header in rendered
    assert "| Urgente | 0 | 0 | 1 | 1 | **2** |" in rendered
    assert "| **Total** | **0** | **1** | **2** | **1** | **4** |" in rendered


def test_cli_evaluate_outputs_comparison_and_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pred_csv = tmp_path / "salida.csv"
    assert (
        main(
            [
                "run",
                "--input",
                "problema-6/06_derivaciones/derivaciones.csv",
                "--output",
                str(pred_csv),
                "--provider",
                "rules",
            ]
        )
        == 0
    )

    exit_code = main(
        [
            "evaluate",
            "--input",
            "problema-6/06_derivaciones/derivaciones.csv",
            "--labels",
            "problema-6/06_derivaciones/etiquetas.csv",
            "--predictions",
            str(pred_csv),
        ]
    )

    assert exit_code == 0
    out = capsys.readouterr().out
    assert "Errores críticos (Urgente -> Regular)" in out
    assert "Recall seguro de Urgentes" in out
    assert "Especialidad Precision (Macro)" in out
    assert "Especialidad Recall (Macro)" in out
    assert "Especialidad Macro-F1" in out
    assert "Urgencia Precision (Macro)" in out
    assert "Urgencia Recall (Macro)" in out
    assert "Urgencia Macro-F1" in out
    assert "Tasa Revisión humana" in out
    assert "Tokens de entrada totales" in out
    assert "Tokens de salida totales" in out
    assert "Costo estimado total (USD)" in out
    assert "Regla simple" in out
    assert "Matriz de confusión — Urgencia (Componente IA)" in out
    assert "Matriz de confusión — Especialidad (Componente IA)" in out
    assert "| **Total** |" in out
    assert "| **40** |" in out
