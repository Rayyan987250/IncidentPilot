"""NiceGUI operations console. HTTP only; session history is not persisted."""

from __future__ import annotations

from typing import Any

import httpx
from nicegui import ui

from app.console.client import (
    api_base,
    build_incident_payload,
    create_investigation,
    fetch_json,
    fetch_scenarios,
)
from app.console.components import (
    dependency_table,
    empty_state,
    error_banner,
    key_value,
    metric_card,
    nav_button,
    page_header,
    render_evidence_table,
    render_result,
    section_header,
)
from app.console.formatters import run_label
from app.console.session import SessionRuns
from app.console.theme import NAV_GROUPS, THEME_CSS
from app.core.config import get_settings

_SERVICES = ("", "payment-service", "order-service", "notification-service")
_ENVS = ("", "production", "staging")
_SEVS = ("", "sev-1", "sev-2", "sev-3", "unknown")


def _field(widget: Any) -> Any:
    widget.props("outlined dense")
    widget.classes("w-full")
    return widget


def _build_shell() -> None:
    settings = get_settings()
    base = api_base(settings)
    runs = SessionRuns()
    state = {"page": "overview", "selected": 0}
    dark = ui.dark_mode()
    dark.enable()

    ui.add_css(THEME_CSS)
    ui.colors(primary="#2563EB")

    with ui.header().classes("ip-top items-center justify-between px-4"):
        with ui.row().classes("items-center gap-3"):
            menu = ui.button(icon="menu").props("flat dense")
            menu.classes("ip-ghost")
            ui.html('<span class="ip-brand-mark">IP</span>')
            ui.label("IncidentPilot").classes("text-base font-medium")
            ui.label("Operations console").classes("ip-muted text-sm")
        with ui.row().classes("items-center gap-3"):
            api_status = ui.label("API …").classes("text-sm ip-muted")
            theme_btn = ui.button("Light theme").props("flat dense no-caps")
            theme_btn.classes("ip-ghost")

    drawer = ui.left_drawer(value=True, bordered=True)
    drawer.classes("ip-side")
    drawer.props("breakpoint=0 width=248")
    with drawer:
        with ui.row().classes("items-center gap-2 px-3 pt-4 pb-2"):
            ui.html('<span class="ip-brand-mark">IP</span>')
            with ui.column().classes("gap-0"):
                ui.label("IncidentPilot").classes("text-sm font-medium")
                ui.label("Lab operations").classes("ip-muted text-xs")
        nav_host = ui.column().classes("w-full gap-0 px-2 pb-4")

    content = ui.column().classes("ip-main gap-0")

    def selected_run() -> dict[str, Any] | None:
        return runs.get(int(state["selected"]))

    def set_theme(enabled: bool) -> None:
        if enabled:
            dark.enable()
            theme_btn.set_text("Light theme")
        else:
            dark.disable()
            theme_btn.set_text("Dark theme")

    def toggle_theme() -> None:
        set_theme(not bool(dark.value))

    theme_btn.on_click(toggle_theme)
    menu.on_click(drawer.toggle)

    def redraw_nav() -> None:
        nav_host.clear()
        with nav_host:
            for group, items in NAV_GROUPS:
                ui.label(group).classes("ip-nav-group")
                for key, label, icon in items:
                    nav_button(label, icon, state["page"] == key, lambda k=key: show(k))

    def show(page: str) -> None:
        state["page"] = page
        redraw_nav()
        content.clear()
        with content:
            if page == "overview":
                render_overview()
            elif page == "new":
                render_new()
            elif page == "investigations":
                render_investigations()
            elif page == "evidence":
                render_evidence()
            elif page == "knowledge":
                render_knowledge()
            elif page == "evaluation":
                render_evaluation()
            elif page == "observability":
                render_observability()
            else:
                render_settings()

    def render_overview() -> None:
        page_header(
            "Overview",
            "Live counts and dependency health from the API. No synthetic activity.",
        )
        host = ui.column().classes("w-full gap-3")
        with host:
            ui.spinner(size="md")
            ui.label("Loading overview…").classes("ip-muted text-sm")

        async def load() -> None:
            host.clear()
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    health = await fetch_json(client, f"{base}/health")
                    deps = await fetch_json(client, f"{base}/health/dependencies")
                    scenarios = await fetch_json(client, f"{base}/v1/scenarios")
                    tools = await fetch_json(client, f"{base}/v1/tools")
            except Exception as exc:
                with host:
                    error_banner(f"API unavailable: {type(exc).__name__}")
                api_status.set_text("API down")
                api_status.classes(replace="text-sm ip-badge-crit")
                return
            api_status.set_text(f"API {health.get('status', 'unknown')}")
            api_status.classes(replace="text-sm ip-badge-ok")
            with host:
                with ui.element("div").classes("ip-metrics"):
                    metric_card("Scenarios", str(len(scenarios.get("scenarios") or [])))
                    metric_card("Read-only tools", str(len(tools.get("tools") or [])))
                    metric_card("Session investigations", str(len(runs)))
                    overall = str(deps.get("status") or "unknown")
                    metric_card("Dependency health", overall)
                with ui.element("div").classes("ip-card w-full"):
                    section_header("Dependencies")
                    dependency_table(deps.get("checks") or {})
                last = runs.get(0)
                if last is None:
                    empty_state("No investigation has been run in this session.")
                else:
                    section_header("Recent session activity")
                    render_result(last)

        ui.timer(0.05, load, once=True)

    def render_new() -> None:
        page_header(
            "New Investigation",
            "Submit a lab scenario. Tools are read-only. Results stay in this browser session.",
        )
        with ui.element("div").classes("ip-card w-full"):
            section_header("Incident information")
            incident = _field(ui.select([], label="Scenario", with_input=True))
            description = _field(ui.textarea("Description"))
            ui.label("Describe the observed symptoms. Do not paste secrets.").classes(
                "ip-muted text-xs mb-2"
            )
            section_header("Service and environment")
            with ui.element("div").classes("ip-form-grid"):
                service = _field(ui.select(list(_SERVICES), label="Affected service", value=""))
                environment = _field(ui.select(list(_ENVS), label="Environment", value=""))
            section_header("Severity")
            severity = _field(ui.select(list(_SEVS), label="Severity", value=""))
            section_header("Time window")
            ui.label("Leave blank if the window is unknown. The API will not invent one.").classes(
                "ip-muted text-xs"
            )
            with ui.element("div").classes("ip-form-grid"):
                start = _field(ui.input("Window start").props("type=datetime-local"))
                end = _field(ui.input("Window end").props("type=datetime-local"))
            section_header("Additional context")
            extra = _field(ui.textarea("Additional context"))
            status = ui.label("Idle").classes("ip-muted text-sm mt-2")
            loading = ui.row().classes("items-center gap-2 mt-2")
            loading.set_visibility(False)
            with loading:
                ui.spinner(size="sm")
                ui.label("Investigation running…").classes("ip-muted text-sm")
            run_btn = ui.button("Run investigation")
            run_btn.props("unelevated no-caps")
            run_btn.classes("ip-primary mt-3")
            result_host = ui.column().classes("w-full mt-4")

            async def load_scenarios() -> None:
                try:
                    async with httpx.AsyncClient(timeout=8.0) as client:
                        names = await fetch_scenarios(client, base)
                    incident.options = names
                    if names and not incident.value:
                        incident.value = names[0]
                except Exception as exc:
                    status.set_text(f"Could not load scenarios: {type(exc).__name__}")

            async def run_case() -> None:
                if not incident.value or not str(description.value or "").strip():
                    status.set_text("Scenario and description are required.")
                    return
                payload = build_incident_payload(
                    incident_id=str(incident.value),
                    description=str(description.value),
                    affected_service=str(service.value) or None,
                    environment=str(environment.value) or None,
                    severity=str(severity.value) or None,
                    time_window_start=str(start.value or "").strip() or None,
                    time_window_end=str(end.value or "").strip() or None,
                    additional_context=str(extra.value or ""),
                )
                status.set_text("Investigating…")
                loading.set_visibility(True)
                run_btn.disable()
                try:
                    async with httpx.AsyncClient(timeout=300.0) as client:
                        code, body = await create_investigation(client, base, payload)
                except Exception as exc:
                    status.set_text(f"Request failed: {type(exc).__name__}")
                    result_host.clear()
                    with result_host:
                        error_banner(f"Request failed: {type(exc).__name__}")
                    return
                finally:
                    loading.set_visibility(False)
                    run_btn.enable()
                if code >= 400:
                    message = str(body.get("error") or "Request failed")
                    if body.get("code"):
                        message = f"{body.get('code')}: {message}"
                    status.set_text(f"Error {code}: {message}")
                    result_host.clear()
                    with result_host:
                        error_banner(message)
                    return
                runs.add(body)
                state["selected"] = 0
                status.set_text("Complete")
                result_host.clear()
                with result_host:
                    render_result(body)

            run_btn.on_click(run_case)
            ui.timer(0.05, load_scenarios, once=True)

    def render_investigations() -> None:
        page_header(
            "Investigations",
            "History is session-only. Refreshing the page clears this list.",
        )
        if not runs.items:
            empty_state("No investigations in this session.")
            return
        columns = [
            {"name": "label", "label": "Run", "field": "label", "align": "left"},
            {"name": "incident", "label": "Scenario", "field": "incident", "align": "left"},
            {"name": "outcome", "label": "Outcome", "field": "outcome", "align": "left"},
            {"name": "knowledge", "label": "Knowledge", "field": "knowledge", "align": "left"},
            {"name": "rounds", "label": "Rounds", "field": "rounds", "align": "left"},
        ]
        rows = []
        for index, item in enumerate(runs.items):
            request = item.get("request") or {}
            rows.append(
                {
                    "index": index,
                    "label": run_label(index, item),
                    "incident": request.get("incident_id"),
                    "outcome": item.get("outcome"),
                    "knowledge": item.get("knowledge_status"),
                    "rounds": item.get("diagnostic_rounds"),
                }
            )
        table = ui.table(columns=columns, rows=rows, row_key="index")
        table.classes("w-full ip-card")
        table.props("flat dense")
        detail = ui.column().classes("w-full mt-3")

        def show_selected(index: int) -> None:
            state["selected"] = index
            detail.clear()
            payload = selected_run()
            with detail:
                if payload is None:
                    empty_state("Select a session run.")
                else:
                    render_result(payload)

        def on_row(event: Any) -> None:
            args = event.args
            row = args[1] if isinstance(args, list) and len(args) > 1 else args
            if isinstance(row, dict) and "index" in row:
                show_selected(int(row["index"]))

        table.on("rowClick", on_row)
        show_selected(int(state["selected"]))

    def render_evidence() -> None:
        page_header(
            "Evidence Explorer",
            "Telemetry from the selected session run. [K#] citations are not evidence.",
        )
        payload = selected_run()
        if payload is None:
            empty_state("Run an investigation in this session, then return here.")
            return
        request = payload.get("request") or {}
        ui.label(f"Selected run: {request.get('incident_id')}").classes("text-sm mb-2")
        with ui.element("div").classes("ip-form-grid mb-3"):
            tool_filter = _field(ui.input("Filter by tool"))
            status_filter = _field(
                ui.select(["", "ok", "unknown", "error", "rejected"], label="Status", value="")
            )
        host = ui.column().classes("w-full")

        def draw() -> None:
            host.clear()
            needle = str(tool_filter.value or "").strip().lower()
            wanted = str(status_filter.value or "").strip()
            rows = list(payload.get("evidence") or [])
            if needle:
                rows = [row for row in rows if needle in str(row.get("tool_name") or "").lower()]
            if wanted:
                rows = [row for row in rows if str(row.get("execution_status") or "") == wanted]
            with host:
                render_evidence_table(rows)

        tool_filter.on_value_change(lambda _: draw())
        status_filter.on_value_change(lambda _: draw())
        draw()

    def render_knowledge() -> None:
        page_header(
            "Knowledge Base",
            "Resolved knowledge citations from the selected investigation.",
        )
        payload = selected_run()
        if payload is None:
            empty_state("No session run is selected.")
            return
        knowledge = payload.get("knowledge") or {}
        citations = list(knowledge.get("citations") or [])
        passages = {
            item.get("citation_id"): item for item in (knowledge.get("passages") or []) if item
        }
        request = payload.get("request") or {}
        key_value(
            [
                ("Scenario", str(request.get("incident_id") or "—")),
                ("Knowledge status", str(payload.get("knowledge_status") or "—")),
                ("Citation count", str(len(citations))),
                ("Index version", str(knowledge.get("index_version_number") or "—")),
            ]
        )
        if not citations:
            empty_state("This run returned no resolvable knowledge citations.")
            return
        columns = [
            {"name": "citation", "label": "Citation", "field": "citation", "align": "left"},
            {"name": "title", "label": "Document", "field": "title", "align": "left"},
            {"name": "type", "label": "Type", "field": "type", "align": "left"},
            {"name": "path", "label": "Source", "field": "path", "align": "left"},
            {"name": "excerpt", "label": "Excerpt", "field": "excerpt", "align": "left"},
        ]
        rows = []
        for citation in citations:
            cid = citation.get("citation_id")
            passage = passages.get(cid) or {}
            rows.append(
                {
                    "citation": f"[{cid}]",
                    "title": citation.get("title"),
                    "type": citation.get("document_type"),
                    "path": citation.get("source_path"),
                    "excerpt": str(passage.get("content") or "")[:240],
                }
            )
        table = ui.table(columns=columns, rows=rows, row_key="citation")
        table.classes("w-full ip-card mt-3")
        table.props("flat dense wrap-cells")

    def render_evaluation() -> None:
        page_header(
            "Evaluation",
            "Baselines are local files. This API does not serve evaluation scores.",
        )
        empty_state(
            "No evaluation endpoint is available. Reports remain under docs/evaluation/reports/."
        )

    def render_observability() -> None:
        page_header(
            "Observability",
            "Dependency reachability from the API. Traces stay in Phoenix.",
        )
        host = ui.column().classes("w-full gap-3")
        with host:
            ui.spinner(size="md")

        async def load() -> None:
            host.clear()
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    deps = await fetch_json(client, f"{base}/health/dependencies")
            except Exception as exc:
                with host:
                    error_banner(f"Dependency check failed: {type(exc).__name__}")
                return
            with host:
                with ui.element("div").classes("ip-card w-full"):
                    section_header(f"Overall {deps.get('status')}")
                    dependency_table(deps.get("checks") or {})
                key_value([("Phoenix UI", settings.phoenix_endpoint)])

        ui.timer(0.05, load, once=True)

    def render_settings() -> None:
        page_header(
            "Settings",
            "Read-only values from the console process. Nothing here is writable.",
        )
        key_value(
            [
                ("API URL", base),
                ("Console", f"{settings.console_host}:{settings.console_port}"),
                ("Configured chat model", settings.ollama_chat_model),
                ("Chat model role", "Live planner uses this model when Ollama is reachable"),
                ("Embedding model", settings.ollama_embed_model),
                ("Phoenix", settings.phoenix_endpoint),
            ]
        )

    redraw_nav()
    show("overview")


def run_console() -> None:
    settings = get_settings()

    @ui.page("/")
    def index() -> None:
        _build_shell()

    ui.run(
        title="IncidentPilot",
        host=settings.console_host,
        port=settings.console_port,
        reload=False,
        show=False,
    )


def main() -> None:
    run_console()
