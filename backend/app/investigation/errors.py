from app.core.errors import IncidentPilotError


class InvestigationError(IncidentPilotError):
    def __init__(self, message: str, *, code: str, status_code: int = 400) -> None:
        super().__init__(message, status_code=status_code)
        self.code = code
        self.error_type = "investigation_error"


class ToolError(InvestigationError):
    def __init__(self, message: str, *, code: str = "tool_error", status_code: int = 400) -> None:
        super().__init__(message, code=code, status_code=status_code)
