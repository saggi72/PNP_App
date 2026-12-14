"""Scenario report: Markdown and JSON output."""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from pnp_simlab.scenario.scenario import ScenarioResult

MAX_TIMELINE_ROWS = 200


def write_report(result: ScenarioResult, report_dir: Path) -> tuple[Path, Path]:
    """Write the Markdown and JSON reports; returns both paths."""
    report_dir.mkdir(parents=True, exist_ok=True)
    markdown_path = report_dir / f"{result.name}.md"
    json_path = report_dir / f"{result.name}.json"
    markdown_path.write_text(_markdown(result), encoding="utf-8")
    json_path.write_text(
        json.dumps(_json_data(result), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return markdown_path, json_path


def _markdown(result: ScenarioResult) -> str:
    status = "ĐẠT" if result.passed else "KHÔNG ĐẠT"
    lines = [
        f"# Báo cáo kịch bản: {result.name}",
        "",
        f"- Kết quả: **{status}**",
        f"- Số lần đặt: {result.placements}",
        f"- Sai số lớn nhất: {result.max_error_mm:.4f} mm",
        f"- Mã lỗi app: {', '.join(result.app_errors) if result.app_errors else 'không có'}",
        f"- Lỗi feeder: {', '.join(result.feeder_errors) if result.feeder_errors else 'không có'}",
        "",
        "## Kỳ vọng",
        "",
        "| Kỳ vọng | Kết quả | Chi tiết |",
        "| --- | --- | --- |",
    ]
    for name, ok, detail in result.checks:
        lines.append(f"| {name} | {'Đạt' if ok else 'Không đạt'} | {detail} |")
    lines.extend(["", "## Dòng thời gian sự kiện", "", "| t (s) | Loại | Nội dung |", "| --- | --- | --- |"])
    for event in result.events[:MAX_TIMELINE_ROWS]:
        message = event.message.replace("|", "\\|")
        lines.append(f"| {event.sim_time:.3f} | {event.category} | {message} |")
    if len(result.events) > MAX_TIMELINE_ROWS:
        lines.append(f"| ... | ... | còn {len(result.events) - MAX_TIMELINE_ROWS} sự kiện |")
    lines.append("")
    return "\n".join(lines)


def _json_data(result: ScenarioResult) -> dict[str, object]:
    return {
        "name": result.name,
        "passed": result.passed,
        "placements": result.placements,
        "max_error_mm": result.max_error_mm,
        "app_errors": result.app_errors,
        "feeder_errors": result.feeder_errors,
        "checks": [
            {"name": name, "ok": ok, "detail": detail}
            for name, ok, detail in result.checks
        ],
        "events": [asdict(event) for event in result.events],
    }
