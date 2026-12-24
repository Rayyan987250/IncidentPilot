"""Reusable console components. Styling comes from theme tokens."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from nicegui import ui

from app.console.formatters import kind_label, knowledge_tone, outcome_tone, tool_tone


def page_header(title: str, description: str) -> None:
    ui.label(title).classes("ip-title")
    ui.label(description).classes("ip-muted text-sm mb-4")


def section_header(title: str) -> None:
    ui.label(title).classes("ip-section")


def status_badge(text: str, tone: str) -> None:
    ui.label(text).classes(f"ip-badge ip-badge-{tone}")


def metric_card(label: str, value: str) -> None:
    with ui.element("div").classes("ip-metric"):
        ui.label(label).classes("ip-kicker")
        ui.label(value).classes("ip-metric-value")


def empty_state(message: str) -> None:
    with ui.element("div").classes("ip-empty w-full"):
        ui.label(message).classes("ip-muted text-sm")


def error_banner(message: str) -> None:
    with ui.element("div").classes("ip-error w-full"):
        ui.label(message).classes("text-sm")


def key_value(rows: list[tuple[str, str]]) -> None:
    with ui.element("div").classes("ip-card w-full"):
        for label, value in rows:
            with ui.row().classes("w-full justify-between items-start py-1 gap-4"):
                ui.label(label).classes("ip-muted text-sm")
                ui.label(value or "—").classes("text-sm text-right")


def render_result(payload: dict[str, Any]) -> None:
    outcome = str(payload.get("outcome") or "unknown")
    knowledge = str(payload.get("knowledge_status") or "unused")
    with ui.element("div").classes("ip-card w-full"):
        section_header("Investigation outcome")
        with ui.row().classes("items-center gap-2 flex-wrap"):
            status_badge(outcome, outcome_tone(outcome))
            status_badge(knowledge, knowledge_tone(knowledge))
            ui.label(f"Diagnostic rounds: {payload.get('diagnostic_rounds')}").classes(
                "ip-muted text-sm"
            )
            ui.label(
                f"Planner: {payload.get('planner_id') or 'unknown'} · "
                f"{payload.get('planner_mode') or 'unknown'}"
            ).classes("ip-muted text-sm")

    report = payload.get("report") or {}
    if report:
        with ui.element("div").classes("ip-card w-full mt-3"):
            section_header("Summary and report")
            ui.label(str(report.get("executive_summary") or "")).classes("text-sm")
            ui.label(f"Scope: {report.get('incident_scope') or '—'}").classes("text-sm mt-2")
            ui.label("Root-cause assessment").classes("ip-kicker mt-3")
            ui.label(str(report.get("root_cause_assessment") or "")).classes("text-sm")
            steps = report.get("recommended_next_steps") or []
            if steps:
                ui.label("Next steps (lab only)").classes("ip-kicker mt-3")
                for step in steps:
                    ui.label(str(step)).classes("text-sm ip-muted")
            cites = report.get("knowledge_citation_ids") or []
            evds = report.get("supporting_evidence_ids") or []
            ui.label(f"Knowledge citations: {', '.join(cites) or 'none'}").classes("text-sm mt-2")
            ui.label(f"Supporting evidence: {', '.join(evds) or 'none'}").classes("text-sm")
            symptoms = report.get("observed_symptoms") or []
            if symptoms:
                ui.label("Observed symptoms").classes("ip-kicker mt-3")
                for item in symptoms:
                    ui.label(str(item)).classes("text-sm")
            contradicted = report.get("weakened_or_contradicted") or []
            if contradicted:
                ui.label("Weakened or contradicted").classes("ip-kicker mt-3")
                for item in contradicted:
                    ui.label(str(item)).classes("text-sm")
            report_limits = report.get("limitations") or []
            if report_limits:
                ui.label("Report limitations").classes("ip-kicker mt-3")
                for item in report_limits:
                    ui.label(str(item)).classes("text-sm ip-muted")

    with ui.element("div").classes("ip-card w-full mt-3"):
        section_header("Hypotheses")
        hyps = payload.get("hypotheses") or []
        if not hyps:
            ui.label("None recorded.").classes("text-sm ip-muted")
        for hyp in hyps:
            ui.label(
                f"{hyp.get('hypothesis_id')} · {hyp.get('status')} · {hyp.get('statement')}"
            ).classes("text-sm")

    with ui.element("div").classes("w-full mt-3"):
        section_header("Evidence")
        render_evidence_table(list(payload.get("evidence") or []))

    knowledge = payload.get("knowledge") or {}
    citations = list(knowledge.get("citations") or [])
    passages = {
        item.get("citation_id"): item for item in (knowledge.get("passages") or []) if item
    }
    with ui.element("div").classes("ip-card w-full mt-3"):
        section_header("Knowledge citations")
        if not citations:
            report_cites = (payload.get("report") or {}).get("knowledge_citation_ids") or []
            if not report_cites:
                ui.label("None returned on this run.").classes("text-sm ip-muted")
            for citation in report_cites:
                ui.label(f"[{citation}] unresolved").classes("text-sm")
        for citation in citations:
            cid = citation.get("citation_id")
            passage = passages.get(cid) or {}
            ui.label(
                f"[{cid}] {citation.get('title') or 'untitled'} · "
                f"{citation.get('document_type') or 'unknown'}"
            ).classes("text-sm")
            ui.label(str(citation.get("source_path") or "")).classes("ip-mono ip-muted text-xs")
            excerpt = str(passage.get("content") or "")[:280]
            if excerpt:
                ui.label(excerpt).classes("text-sm ip-muted")

    limitations = payload.get("limitations") or []
    with ui.element("div").classes("ip-card w-full mt-3"):
        section_header("Limitations")
        if not limitations:
            ui.label("None recorded.").classes("text-sm ip-muted")
        for item in limitations:
            ui.label(str(item)).classes("text-sm ip-muted")


def render_evidence_table(evidence: list[dict[str, Any]]) -> None:
    if not evidence:
        empty_state("No evidence records on this run.")
        return
    columns = [
        {
            "name": "evidence_id",
            "label": "Evidence ID",
            "field": "evidence_id",
            "align": "left",
            "style": "white-space: nowrap",
            "headerStyle": "white-space: nowrap",
        },
        {"name": "tool_name", "label": "Tool", "field": "tool_name", "align": "left"},
        {"name": "kind", "label": "Kind", "field": "kind", "align": "left"},
        {
            "name": "execution_status",
            "label": "Status",
            "field": "execution_status",
            "align": "left",
            "style": "white-space: nowrap",
        },
        {"name": "observation", "label": "Observation", "field": "observation", "align": "left"},
    ]
    rows = [
        {
            "evidence_id": row.get("evidence_id"),
            "tool_name": row.get("tool_name"),
            "kind": kind_label(str(row.get("observation_kind") or "")),
            "execution_status": row.get("execution_status"),
            "observation": str(row.get("observation") or "")[:160],
        }
        for row in evidence
    ]
    table = ui.table(columns=columns, rows=rows, row_key="evidence_id")
    table.classes("w-full ip-card")
    table.props("flat dense wrap-cells")
    for row in evidence:
        tone = tool_tone(str(row.get("execution_status") or ""))
        title = (
            f"{row.get('evidence_id')} · "
            f"{kind_label(str(row.get('observation_kind') or ''))}"
        )
        with ui.expansion(title).classes("w-full"):
            status_badge(str(row.get("execution_status") or ""), tone)
            ui.label(str(row.get("source_path") or "")).classes("ip-mono ip-muted")
            originals = row.get("original_evidence_ids") or []
            ui.label(
                "Original IDs: " + (", ".join(str(item) for item in originals) or "none")
            ).classes("text-sm")
            ui.label(
                f"Service: {row.get('service') or '—'} · "
                f"Environment: {row.get('environment') or '—'}"
            ).classes("text-sm ip-muted")
            ui.label(str(row.get("observation"))).classes("ip-mono")
            limits = row.get("limitations") or []
            if limits:
                ui.label("Limitations: " + ", ".join(str(item) for item in limits)).classes(
                    "text-sm ip-muted"
                )


def dependency_table(checks: dict[str, Any]) -> None:
    columns = [
        {"name": "name", "label": "Dependency", "field": "name", "align": "left"},
        {"name": "status", "label": "Status", "field": "status", "align": "left"},
    ]
    rows = [{"name": name, "status": str(value)} for name, value in checks.items()]
    table = ui.table(columns=columns, rows=rows, row_key="name")
    table.classes("w-full")
    table.props("flat dense hide-bottom")


def nav_button(
    label: str,
    icon: str,
    active: bool,
    handler: Callable[[], None],
) -> None:
    classes = "ip-nav-btn"
    if active:
        classes += " ip-nav-active"
    button = ui.button(label, icon=icon, on_click=handler)
    button.props("flat no-caps align=left")
    button.classes(classes)
