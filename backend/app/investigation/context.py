"""Build investigation context. Do not invent a time window."""

from __future__ import annotations

from app.investigation.errors import InvestigationError
from app.investigation.timewindow import normalize_window
from app.schemas.investigation import (
    ALLOWED_ENVIRONMENTS,
    ALLOWED_SCENARIOS,
    ALLOWED_SERVICES,
    ALLOWED_SEVERITIES,
    IncidentRequest,
    InvestigationContext,
)

_DEPENDENCIES = {
    "payment-service": ("order-service", "notification-service"),
    "order-service": ("payment-service", "notification-service"),
    "notification-service": ("order-service", "payment-service"),
}


def build_investigation_context(request: IncidentRequest) -> InvestigationContext:
    missing: list[str] = []
    if request.incident_id not in ALLOWED_SCENARIOS:
        raise InvestigationError(
            f"unknown incident_id {request.incident_id}",
            code="unknown_scenario",
        )
    if not request.description.strip():
        raise InvestigationError("description must not be empty", code="invalid_request")
    service = request.affected_service
    if service is not None and service not in ALLOWED_SERVICES:
        raise InvestigationError("affected_service is not allowlisted", code="invalid_request")
    environment = request.environment
    if environment is not None and environment not in ALLOWED_ENVIRONMENTS:
        raise InvestigationError("environment is not allowlisted", code="invalid_request")
    severity = request.severity
    if severity is not None and severity not in ALLOWED_SEVERITIES:
        raise InvestigationError("severity is not allowlisted", code="invalid_request")
    start, end, window_notes = normalize_window(
        request.time_window_start,
        request.time_window_end,
    )
    if start is None or end is None:
        missing.append("time_window")
    if service is None:
        missing.append("affected_service")
    if environment is None:
        missing.append("environment")
    if severity is None:
        missing.append("severity")

    services: list[str] = []
    if service:
        services.append(service)
        services.extend(dep for dep in _DEPENDENCIES.get(service, ()) if dep not in services)
    else:
        services.extend(sorted(ALLOWED_SERVICES))

    symptoms: list[str] = []
    text = request.description.strip()
    if text:
        symptoms.append(text)

    return InvestigationContext(
        incident_id=request.incident_id,
        description=text,
        environment=environment,
        severity=severity,
        time_window_start=start,
        time_window_end=end,
        potentially_affected_services=tuple(services),
        known_symptoms=tuple(symptoms),
        missing_information=tuple([*missing, *window_notes]),
        cross_service_dependencies=tuple(
            dep for dep in services if dep != service
        ),
        invented_time_window=False,
    )
