"""Investigation HTTP API. No production remediation, no unrestricted SQL."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.investigation_service import start_investigation
from app.schemas.investigation import ALLOWED_SCENARIOS, IncidentRequest, InvestigationResult
from app.tools.registry import list_tools

router = APIRouter(prefix="/v1", tags=["investigations"])


@router.get("/scenarios")
async def list_scenarios() -> dict[str, list[str]]:
    return {"scenarios": sorted(ALLOWED_SCENARIOS)}


@router.get("/tools")
async def list_diagnostic_tools() -> dict[str, object]:
    return {
        "tools": [
            {
                "name": spec.name,
                "family": spec.family,
                "description": spec.description,
                "read_only": True,
            }
            for spec in list_tools()
        ]
    }


@router.post("/investigations", response_model=InvestigationResult)
async def create_investigation(request: IncidentRequest) -> InvestigationResult:
    return await start_investigation(request)
