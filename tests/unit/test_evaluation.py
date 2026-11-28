"""Unit tests for Experiment Lab, benchmarks, and CSV/JSON/PDF exporters."""

import json

from core.evaluation import (
    ExperimentLabConfig,
    build_experiment_pdf_bytes,
    export_experiment_csv,
    export_experiment_json,
    generate_pdf_report_bytes,
    run_experiment_lab,
)


def test_reproducible_experiment_lab_and_exports() -> None:
    cfg = ExperimentLabConfig(
        request_count=100,
        ambulance_count=10,
        fire_brigade_count=5,
        rescue_vehicle_count=15,
        road_blockage_pct=10.0,
        resource_availability_pct=90.0,
        seed=42,
        csp_wave_size=5,
    )
    report_a = run_experiment_lab(cfg)
    report_b = run_experiment_lab(cfg)

    assert report_a.config.request_count == 100
    assert report_a.blocked_edge_count > 0
    assert report_a.available_vehicle_count == 27  # 90% of 30
    assert report_a.simulation_history_valid
    assert len(report_a.csp_comparison) == 6
    assert len(report_a.graph_comparison) == 4
    assert report_a.simulation_completed_count == report_b.simulation_completed_count

    csv_text = export_experiment_csv(report_a)
    assert "algorithm_name" in csv_text
    assert "Conflict-Directed Backjumping" in csv_text

    json_text = export_experiment_json(report_a)
    parsed = json.loads(json_text)
    assert parsed["config"]["request_count"] == 100
    assert len(parsed["csp_comparison"]) == 6

    pdf_bytes = build_experiment_pdf_bytes(report_a)
    assert pdf_bytes.startswith(b"%PDF-1.4")
    assert pdf_bytes.strip().endswith(b"%%EOF")

    generic_pdf = generate_pdf_report_bytes("Test Title", [("Section 1", ["Line A", "Line B " * 25])])
    assert generic_pdf.startswith(b"%PDF-1.4")
    assert generic_pdf.strip().endswith(b"%%EOF")
