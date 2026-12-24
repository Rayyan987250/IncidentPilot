"""Central design tokens and Quasar overrides for both console themes."""

NAV_GROUPS = (
    (
        "Workspace",
        (
            ("overview", "Overview", "space_dashboard"),
            ("new", "New Investigation", "add_circle_outline"),
            ("investigations", "Investigations", "history"),
        ),
    ),
    (
        "Investigation Data",
        (
            ("evidence", "Evidence Explorer", "fact_check"),
            ("knowledge", "Knowledge Base", "menu_book"),
        ),
    ),
    (
        "System",
        (
            ("evaluation", "Evaluation", "analytics"),
            ("observability", "Observability", "monitor_heart"),
            ("settings", "Settings", "settings"),
        ),
    ),
)

THEME_CSS = """
:root {
  --ip-bg: #F1F5F9;
  --ip-sidebar: #FFFFFF;
  --ip-surface: #FFFFFF;
  --ip-border: #E2E8F0;
  --ip-text: #0F172A;
  --ip-muted: #64748B;
  --ip-active: #2563EB;
  --ip-ok: #15803D;
  --ip-warn: #B45309;
  --ip-crit: #B91C1C;
  --ip-info: #2563EB;
  --ip-ok-bg: #DCFCE7;
  --ip-warn-bg: #FEF3C7;
  --ip-crit-bg: #FEE2E2;
  --ip-info-bg: #DBEAFE;
  --ip-radius: 8px;
  --ip-font: Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
}
body.body--dark {
  --ip-bg: #0B1220;
  --ip-sidebar: #0F172A;
  --ip-surface: #121A2B;
  --ip-border: #263449;
  --ip-text: #F1F5F9;
  --ip-muted: #94A3B8;
  --ip-active: #2563EB;
  --ip-ok: #4ADE80;
  --ip-warn: #FBBF24;
  --ip-crit: #F87171;
  --ip-info: #60A5FA;
  --ip-ok-bg: #14532D;
  --ip-warn-bg: #78350F;
  --ip-crit-bg: #7F1D1D;
  --ip-info-bg: #1E3A8A;
}
html, body, .q-layout, .q-page, .q-page-container, .nicegui-content {
  background: var(--ip-bg) !important;
  color: var(--ip-text) !important;
  font-family: var(--ip-font);
  line-height: 1.5;
}
.q-header, .ip-top {
  background: var(--ip-surface) !important;
  color: var(--ip-text) !important;
  border-bottom: 1px solid var(--ip-border);
  box-shadow: none !important;
  flex-wrap: wrap;
  min-height: 56px;
}
.q-drawer, .ip-side {
  background: var(--ip-sidebar) !important;
  color: var(--ip-text) !important;
  border-right: 1px solid var(--ip-border) !important;
}
.q-page-container { padding-top: 56px; }
.ip-brand-mark {
  width: 28px; height: 28px; border-radius: 6px;
  background: var(--ip-active); color: #fff;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 700; letter-spacing: 0.02em;
}
.ip-nav-group {
  color: var(--ip-muted);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  padding: 14px 12px 6px;
}
.ip-nav-btn {
  width: 100%;
  justify-content: flex-start;
  color: var(--ip-text) !important;
  border-radius: 6px;
  min-height: 36px;
}
.ip-nav-active {
  background: var(--ip-info-bg) !important;
  color: var(--ip-active) !important;
  box-shadow: inset 3px 0 0 var(--ip-active);
}
.ip-main { width: 100%; max-width: 1120px; min-width: 0; padding: 24px 28px 40px; }
.q-page-container, .q-page { min-width: 0; }
.ip-title { font-size: 22px; font-weight: 650; letter-spacing: -0.02em; color: var(--ip-text); }
.ip-section { font-size: 14px; font-weight: 600; color: var(--ip-text); margin: 4px 0 8px; }
.ip-muted { color: var(--ip-muted) !important; }
.ip-kicker { font-size: 12px; color: var(--ip-muted); font-weight: 500; }
.ip-card, .ip-metric, .ip-empty, .ip-error {
  background: var(--ip-surface) !important;
  border: 1px solid var(--ip-border);
  border-radius: var(--ip-radius);
  color: var(--ip-text);
}
.ip-card { padding: 16px 18px; }
.ip-metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  width: 100%;
}
.ip-metric { padding: 14px 16px; }
.ip-metric-value { font-size: 22px; font-weight: 650; letter-spacing: -0.02em; }
.ip-empty, .ip-error { padding: 16px 18px; }
.ip-error { border-color: var(--ip-crit); }
.ip-badge {
  display: inline-flex; align-items: center;
  border-radius: 999px; padding: 2px 8px;
  font-size: 12px; font-weight: 600; line-height: 18px;
}
.ip-badge-ok { color: var(--ip-ok); background: var(--ip-ok-bg); }
.ip-badge-warn { color: var(--ip-warn); background: var(--ip-warn-bg); }
.ip-badge-crit { color: var(--ip-crit); background: var(--ip-crit-bg); }
.ip-badge-info { color: var(--ip-info); background: var(--ip-info-bg); }
.ip-mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px; line-height: 1.45; white-space: pre-wrap; word-break: break-word;
}
.ip-primary.q-btn { background: var(--ip-active) !important; color: #fff !important; }
.q-btn.ip-ghost { color: var(--ip-text) !important; }
.q-field__control, .q-field__native, .q-field__input, .q-field__label,
.q-field__marginal, .q-item, .q-item__label {
  color: var(--ip-text) !important;
}
.q-field--outlined .q-field__control {
  background: var(--ip-surface) !important;
}
.q-field--outlined .q-field__control:before {
  border-color: var(--ip-border) !important;
}
.q-field--outlined.q-field--focused .q-field__control:after {
  border-color: var(--ip-active) !important;
}
.q-menu, .q-dialog .q-card, .q-tooltip, .q-expansion-item, .q-expansion-item__container {
  background: var(--ip-surface) !important;
  color: var(--ip-text) !important;
  border-color: var(--ip-border) !important;
}
.q-table, .q-table__container, .q-table__card, .q-table thead tr,
.q-table tbody td, .q-table th, .q-table__bottom {
  background: var(--ip-surface) !important;
  color: var(--ip-text) !important;
  border-color: var(--ip-border) !important;
}
.q-table tbody tr:hover td { background: var(--ip-bg) !important; }
.q-table__container, .q-table__middle {
  max-width: 100%;
  overflow-x: auto !important;
}
.ip-nowrap { white-space: nowrap; }
.q-separator { background: var(--ip-border) !important; }
.q-spinner { color: var(--ip-active) !important; }
.ip-form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  width: 100%;
}
@media (max-width: 860px) {
  .ip-main { padding: 16px; }
  .ip-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ip-form-grid { grid-template-columns: 1fr; }
}
@media (max-width: 640px) {
  .ip-top .ip-muted { display: none; }
  .ip-metrics { grid-template-columns: 1fr; }
}
"""
