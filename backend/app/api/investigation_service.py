"""HTTP-facing investigation runner. RAG failures fall back to tools."""

from __future__ import annotations

import logging

from app.investigation.context import build_investigation_context
from app.investigation.errors import InvestigationError
from app.rag.context.assemble import assemble_knowledge_context
from app.rag.errors import RetrievalError
from app.rag.retrieval.service import retrieve_async
from app.schemas.investigation import IncidentRequest, InvestigationResult
from app.schemas.rag import KnowledgeContext
from app.workflows.investigation import empty_knowledge, run_investigation

_log = logging.getLogger("incidentpilot.api")


async def retrieve_for_api(query: str) -> KnowledgeContext:
    try:
        result = await retrieve_async(query)
        return assemble_knowledge_context(result)
    except RetrievalError as exc:
        _log.warning("api retrieval failed code=%s", exc.code)
        return empty_knowledge(query, "retrieval_failed")
    except Exception as exc:
        _log.warning("api retrieval failed type=%s", type(exc).__name__)
        return empty_knowledge(query, "retrieval_failed")


async def start_investigation(request: IncidentRequest) -> InvestigationResult:
    build_investigation_context(request)
    try:
        return await run_investigation(request, retrieve_fn=retrieve_for_api)
    except InvestigationError:
        raise
    except Exception as exc:
        cause = exc.__cause__
        if isinstance(cause, InvestigationError):
            raise cause from exc
        raise InvestigationError(
            "investigation failed",
            code="workflow_failed",
            status_code=500,
        ) from exc
