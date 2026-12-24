"""Investigation package. Import submodules directly to avoid tool cycles."""

__all__ = [
    "EvidenceLedger",
    "build_investigation_context",
    "run_diagnostics",
    "validate_incident_report",
]


def __getattr__(name: str):
    if name == "build_investigation_context":
        from app.investigation.context import build_investigation_context

        return build_investigation_context
    if name == "EvidenceLedger":
        from app.investigation.evidence import EvidenceLedger

        return EvidenceLedger
    if name == "validate_incident_report":
        from app.investigation.report import validate_incident_report

        return validate_incident_report
    if name == "run_diagnostics":
        from app.investigation.session import run_diagnostics

        return run_diagnostics
    raise AttributeError(name)
