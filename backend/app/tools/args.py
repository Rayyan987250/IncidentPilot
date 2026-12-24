"""Typed diagnostic arguments. extra=forbid. No SQL or shell fields."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.investigation.errors import InvestigationError, ToolError
from app.investigation.timewindow import normalize_window
from app.schemas.investigation import ALLOWED_ENVIRONMENTS, ALLOWED_SCENARIOS, ALLOWED_SERVICES

_FORBIDDEN_KEYS = frozenset(
    {
        "sql",
        "query_sql",
        "command",
        "shell",
        "path",
        "write",
        "mutate",
        "remediate",
    }
)


class ToolArgs(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    incident_id: str
    service: str | None = None
    environment: str | None = None
    replica: str | None = None
    time_window_start: datetime | None = None
    time_window_end: datetime | None = None
    needle: str | None = Field(default=None, max_length=80)
    queue: str | None = None

    @field_validator("incident_id")
    @classmethod
    def scenario_id(cls, value: str) -> str:
        if value not in ALLOWED_SCENARIOS:
            raise ValueError(f"unknown scenario {value}")
        return value

    @field_validator("service")
    @classmethod
    def service_ok(cls, value: str | None) -> str | None:
        if value is not None and value not in ALLOWED_SERVICES:
            raise ValueError(f"service not allowlisted: {value}")
        return value

    @field_validator("environment")
    @classmethod
    def env_ok(cls, value: str | None) -> str | None:
        if value is not None and value not in ALLOWED_ENVIRONMENTS:
            raise ValueError(f"environment not allowlisted: {value}")
        return value

    @field_validator("needle")
    @classmethod
    def needle_ok(cls, value: str | None) -> str | None:
        if value is None:
            return value
        lowered = value.lower()
        if any(token in lowered for token in ("drop ", "insert ", "delete ", ";", "|", "$(", "`")):
            raise ValueError("needle contains disallowed characters")
        return value

    @model_validator(mode="after")
    def window_ok(self) -> ToolArgs:
        start, end, _notes = normalize_window(self.time_window_start, self.time_window_end)
        object.__setattr__(self, "time_window_start", start)
        object.__setattr__(self, "time_window_end", end)
        return self


def parse_tool_args(raw: dict[str, object]) -> ToolArgs:
    if any(key in _FORBIDDEN_KEYS for key in raw):
        raise ToolError("tool arguments include a forbidden field", code="invalid_arguments")
    try:
        return ToolArgs.model_validate(raw)
    except InvestigationError as exc:
        raise ToolError(exc.message, code=exc.code) from exc
    except Exception as exc:
        raise ToolError(str(exc), code="invalid_arguments") from exc
