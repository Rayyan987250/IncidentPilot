"""Validate and execute a single allowlisted diagnostic tool."""

from __future__ import annotations

from typing import Any

from app.investigation.errors import ToolError
from app.investigation.evidence import EvidenceLedger
from app.schemas.investigation import ToolCall, ToolExecutionResult
from app.tools.args import parse_tool_args
from app.tools.registry import get_tool


def execute_tool(
    call: ToolCall,
    ledger: EvidenceLedger,
) -> ToolExecutionResult:
    spec = get_tool(call.name)
    args = parse_tool_args(dict(call.arguments))
    try:
        return spec.handler(args, ledger)
    except ToolError:
        raise
    except Exception as exc:
        raise ToolError(f"{spec.name} failed: {type(exc).__name__}", code="tool_failed") from exc


def execute_named(
    name: str,
    arguments: dict[str, Any],
    ledger: EvidenceLedger | None = None,
) -> ToolExecutionResult:
    active = ledger or EvidenceLedger()
    return execute_tool(ToolCall(name=name, arguments=arguments), active)
