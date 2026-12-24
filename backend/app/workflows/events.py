"""Typed LlamaIndex workflow events for a single investigation run."""

from __future__ import annotations

from llama_index.core.workflow import Event, StartEvent, StopEvent

from app.investigation.evidence import EvidenceLedger
from app.investigation.hypotheses import HypothesisBoard
from app.schemas.investigation import IncidentRequest, InvestigationContext, InvestigationResult
from app.schemas.rag import KnowledgeContext


class InvestigationStart(StartEvent):
    request: IncidentRequest


class KnowledgeReady(Event):
    request: IncidentRequest
    context: InvestigationContext
    knowledge: KnowledgeContext
    ledger: EvidenceLedger
    board: HypothesisBoard
    limitations: tuple[str, ...]
    round_index: int = 0
    seen: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = ()


class RoundReady(Event):
    request: IncidentRequest
    context: InvestigationContext
    knowledge: KnowledgeContext
    ledger: EvidenceLedger
    board: HypothesisBoard
    limitations: tuple[str, ...]
    round_index: int
    seen: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]
    force_stop: bool = False


class InvestigationStop(StopEvent):
    investigation: InvestigationResult
