"""CSV, JSON, Markdown, and pure-Python PDF report exporters."""

import csv
import io
import json

from core.evaluation.benchmark import ExperimentSuiteReport
from core.models import AllocationResult, EventLogEntry


def _sanitize_pdf_text(text: str) -> str:
    """Convert arbitrary Unicode text to PDFWinAnsi-safe ASCII and escape parens."""
    ascii_text = text.encode("latin-1", errors="replace").decode("latin-1")
    return ascii_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def generate_pdf_report_bytes(
    title: str,
    sections: list[tuple[str, list[str]]],
) -> bytes:
    """Generate a valid multi-page PDF 1.4 document using pure Python (no external deps)."""
    lines: list[tuple[str, int, str]] = [
        (title, 15, "F2"),
        ("=" * min(85, len(title) + 4), 10, "F1"),
        ("", 10, "F1"),
    ]
    for heading, body_lines in sections:
        lines.append((heading, 12, "F2"))
        for raw_line in body_lines:
            # Wrap long lines cleanly at 92 characters
            text = str(raw_line)
            if len(text) <= 92:
                lines.append((text, 9, "F1"))
            else:
                while len(text) > 92:
                    split_at = text.rfind(" ", 0, 92)
                    if split_at <= 20:
                        split_at = 92
                    lines.append((text[:split_at], 9, "F1"))
                    text = "  " + text[split_at:].lstrip()
                if text:
                    lines.append((text, 9, "F1"))
        lines.append(("", 9, "F1"))

    # Paginate lines across A4 pages (height 842pt, margins top/bottom 50pt)
    pages_lines: list[list[tuple[str, int, str]]] = []
    current_page: list[tuple[str, int, str]] = []
    y = 790
    for item in lines:
        step = item[1] + 5
        if y - step < 55 and current_page:
            pages_lines.append(current_page)
            current_page = []
            y = 790
        current_page.append(item)
        y -= step
    if current_page:
        pages_lines.append(current_page)

    # Assemble PDF objects: 1=Catalog, 2=Pages, 3=Helvetica, 4=Helvetica-Bold, then per-page (Page, Content)
    objects: list[bytes] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")

    page_obj_ids = [5 + 2 * i for i in range(len(pages_lines))]
    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_ids)} >>".encode("ascii"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    for page_idx, p_lines in enumerate(pages_lines):
        content_obj_id = 5 + 2 * page_idx + 1
        stream_cmds = ["BT"]
        y_pos = 790
        for text, font_size, font_key in p_lines:
            safe = _sanitize_pdf_text(text)
            stream_cmds.append(f"/{font_key} {font_size} Tf")
            stream_cmds.append(f"1 0 0 1 48 {y_pos} Tm")
            stream_cmds.append(f"({safe}) Tj")
            y_pos -= font_size + 5
        footer = f"Page {page_idx + 1} of {len(pages_lines)} | Dhaka Emergency AI (Synthetic Model)"
        stream_cmds.append("/F1 8 Tf")
        stream_cmds.append("1 0 0 1 48 30 Tm")
        stream_cmds.append(f"({_sanitize_pdf_text(footer)}) Tj")
        stream_cmds.append("ET")

        stream_bytes = "\n".join(stream_cmds).encode("latin-1", errors="replace")
        page_dict = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {content_obj_id} 0 R >>"
        ).encode("ascii")
        content_obj = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        objects.append(page_dict)
        objects.append(content_obj)

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj_id, obj_body in enumerate(objects, start=1):
        offsets.append(buf.tell())
        buf.write(f"{obj_id} 0 obj\n".encode("ascii"))
        buf.write(obj_body)
        buf.write(b"\nendobj\n")

    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))

    buf.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return buf.getvalue()


def export_allocations_csv(allocations: list[AllocationResult]) -> str:
    """Serialize AllocationResult records to CSV string."""
    output = io.StringIO()
    fieldnames = [
        "emergency_id",
        "vehicle_id",
        "team_id",
        "hospital_id",
        "dispatch_time_min",
        "arrival_time_min",
        "completion_time_min",
        "total_distance_km",
        "operating_cost",
        "hard_constraints_valid",
        "to_scene_path",
        "to_hospital_path",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for rec in allocations:
        writer.writerow(
            {
                "emergency_id": rec.emergency_id,
                "vehicle_id": rec.vehicle_id,
                "team_id": rec.team_id,
                "hospital_id": rec.hospital_id or "",
                "dispatch_time_min": rec.dispatch_time_min,
                "arrival_time_min": rec.arrival_time_min,
                "completion_time_min": rec.completion_time_min,
                "total_distance_km": rec.total_distance_km,
                "operating_cost": rec.operating_cost,
                "hard_constraints_valid": rec.hard_constraints_valid,
                "to_scene_path": " -> ".join(rec.to_scene_path),
                "to_hospital_path": " -> ".join(rec.to_hospital_path),
            }
        )
    return output.getvalue()


def export_event_log_csv(events: list[EventLogEntry]) -> str:
    """Serialize simulation EventLogEntry records to CSV string."""
    output = io.StringIO()
    fieldnames = [
        "event_id",
        "time_min",
        "wall_clock_sec",
        "event_type",
        "description",
        "affected_resources",
        "allocation_changes",
        "reallocation_reason",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for ev in events:
        writer.writerow(
            {
                "event_id": ev.event_id,
                "time_min": ev.time_min,
                "wall_clock_sec": ev.wall_clock_sec,
                "event_type": ev.event_type.value,
                "description": ev.description,
                "affected_resources": "|".join(ev.affected_resources),
                "allocation_changes": " | ".join(ev.allocation_changes),
                "reallocation_reason": ev.reallocation_reason or "",
            }
        )
    return output.getvalue()


def export_experiment_csv(report: ExperimentSuiteReport) -> str:
    """Serialize ExperimentLab CSP + Graph comparison tables to CSV."""
    output = io.StringIO()
    fieldnames = [
        "category",
        "algorithm_name",
        "status_or_metric",
        "runtime_ms",
        "explored_nodes",
        "backtracks",
        "backjumps",
        "peak_memory_kb",
        "hard_constraints_valid",
        "objective_or_cost",
        "avg_response_time_min",
        "resource_utilization_pct",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for row in report.csp_comparison:
        writer.writerow(
            {
                "category": "CSP",
                "algorithm_name": row.algorithm_name,
                "status_or_metric": row.status,
                "runtime_ms": row.runtime_ms,
                "explored_nodes": row.explored_nodes,
                "backtracks": row.backtracks,
                "backjumps": row.backjumps,
                "peak_memory_kb": row.peak_memory_kb,
                "hard_constraints_valid": row.hard_constraints_valid,
                "objective_or_cost": row.objective_score if row.objective_score is not None else "",
                "avg_response_time_min": row.avg_response_time_min if row.avg_response_time_min is not None else "",
                "resource_utilization_pct": row.resource_utilization_pct,
            }
        )
    for g_row in report.graph_comparison:
        writer.writerow(
            {
                "category": "GraphSearch",
                "algorithm_name": g_row.algorithm,
                "status_or_metric": g_row.metric,
                "runtime_ms": g_row.avg_runtime_ms,
                "explored_nodes": g_row.avg_nodes_expanded,
                "backtracks": 0,
                "backjumps": 0,
                "peak_memory_kb": "",
                "hard_constraints_valid": True,
                "objective_or_cost": g_row.avg_path_cost,
                "avg_response_time_min": g_row.avg_time_min,
                "resource_utilization_pct": "",
            }
        )
    return output.getvalue()


def export_experiment_json(report: ExperimentSuiteReport) -> str:
    """Serialize complete ExperimentSuiteReport to formatted JSON."""
    payload = {
        "disclaimer": report.disclaimer,
        "config": {
            "request_count": report.config.request_count,
            "ambulance_count": report.config.ambulance_count,
            "fire_brigade_count": report.config.fire_brigade_count,
            "rescue_vehicle_count": report.config.rescue_vehicle_count,
            "road_blockage_pct": report.config.road_blockage_pct,
            "resource_availability_pct": report.config.resource_availability_pct,
            "severity_distribution": list(report.config.severity_distribution),
            "deadline_minutes": report.config.deadline_minutes,
            "seed": report.config.seed,
        },
        "simulation_summary": {
            "completed": report.simulation_completed_count,
            "pending": report.simulation_pending_count,
            "failed": report.simulation_failed_count,
            "coverage_pct": report.simulation_coverage_pct,
            "avg_response_time_min": report.simulation_avg_response_min,
            "resource_utilization_pct": report.simulation_resource_utilization_pct,
            "history_valid": report.simulation_history_valid,
        },
        "csp_comparison": [
            {
                "algorithm_name": r.algorithm_name,
                "status": r.status,
                "runtime_ms": r.runtime_ms,
                "explored_nodes": r.explored_nodes,
                "backtracks": r.backtracks,
                "backjumps": r.backjumps,
                "constraint_checks": r.constraint_checks,
                "peak_memory_kb": r.peak_memory_kb,
                "hard_constraints_valid": r.hard_constraints_valid,
                "objective_score": r.objective_score,
                "avg_response_time_min": r.avg_response_time_min,
                "resource_utilization_pct": r.resource_utilization_pct,
            }
            for r in report.csp_comparison
        ],
        "graph_comparison": [
            {
                "algorithm": g.algorithm,
                "metric": g.metric,
                "queries_evaluated": g.queries_evaluated,
                "success_rate": g.success_rate,
                "avg_runtime_ms": g.avg_runtime_ms,
                "avg_nodes_expanded": g.avg_nodes_expanded,
                "avg_path_cost": g.avg_path_cost,
                "avg_distance_km": g.avg_distance_km,
                "avg_time_min": g.avg_time_min,
                "avg_hops": g.avg_hops,
                "optimality_gap_pct": g.optimality_gap_pct,
            }
            for g in report.graph_comparison
        ],
    }
    return json.dumps(payload, indent=2)


def build_experiment_pdf_bytes(report: ExperimentSuiteReport) -> bytes:
    """Build a downloadable PDF summary report from an ExperimentSuiteReport."""
    sections: list[tuple[str, list[str]]] = [
        (
            "1. Experimental Configuration & Disclaimer",
            [
                report.disclaimer,
                f"Seed: {report.config.seed} | Requests: {report.config.request_count} | "
                f"Fleet (Amb/Fire/Rescue): {report.config.ambulance_count}/{report.config.fire_brigade_count}/{report.config.rescue_vehicle_count}",
                f"Road Blockage: {report.config.road_blockage_pct}% ({report.blocked_edge_count} edges) | "
                f"Resource Availability: {report.config.resource_availability_pct}% ({report.available_vehicle_count} vehicles)",
                f"Execution Wall Time: {report.execution_wall_sec} sec",
            ],
        ),
        (
            "2. Multi-Trip Simulation Summary",
            [
                f"Completed: {report.simulation_completed_count} | Pending: {report.simulation_pending_count} | Failed: {report.simulation_failed_count}",
                f"Coverage Rate: {report.simulation_coverage_pct}% | Avg Response Time: {report.simulation_avg_response_min} min | "
                f"Resource Utilization: {report.simulation_resource_utilization_pct}%",
                f"Hard-Constraint History Valid: {report.simulation_history_valid}",
            ],
        ),
        (
            "3. CSP Solver & Heuristic Comparison",
            [
                f"{r.algorithm_name}: status={r.status}, time={r.runtime_ms}ms, nodes={r.explored_nodes}, "
                f"bt={r.backtracks}, bj={r.backjumps}, mem={r.peak_memory_kb}KB, valid={r.hard_constraints_valid}, obj={r.objective_score}"
                for r in report.csp_comparison
            ],
        ),
        (
            "4. Graph Search Comparison",
            [
                f"{g.algorithm} ({g.metric}): avg_ms={g.avg_runtime_ms}, expanded={g.avg_nodes_expanded}, "
                f"avg_cost={g.avg_path_cost}, dist={g.avg_distance_km}km, time={g.avg_time_min}m, hops={g.avg_hops}, gap={g.optimality_gap_pct}%"
                for g in report.graph_comparison
            ],
        ),
    ]
    return generate_pdf_report_bytes(
        "Dhaka Emergency AI - Experiment & Benchmark Report",
        sections,
    )
