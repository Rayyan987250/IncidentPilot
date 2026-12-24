"""Controlled RAG errors. Do not leak filesystem internals beyond relative paths."""

from app.core.errors import IncidentPilotError


class RagError(IncidentPilotError):
    def __init__(self, message: str, *, code: str, status_code: int = 400) -> None:
        super().__init__(message, status_code=status_code)
        self.code = code
        self.error_type = "rag_error"


class RegistryError(RagError):
    def __init__(self, message: str, *, code: str = "registry_invalid") -> None:
        super().__init__(message, code=code, status_code=400)


class DocumentNotAllowedError(RagError):
    def __init__(self, message: str, *, code: str = "document_not_allowed") -> None:
        super().__init__(message, code=code, status_code=403)


class FrontmatterError(RagError):
    def __init__(self, message: str, *, code: str = "frontmatter_invalid") -> None:
        super().__init__(message, code=code, status_code=400)


class IndexLifecycleError(RagError):
    def __init__(self, message: str, *, code: str = "index_lifecycle") -> None:
        super().__init__(message, code=code, status_code=409)


class EmbeddingError(RagError):
    def __init__(self, message: str, *, code: str = "embedding_failed") -> None:
        super().__init__(message, code=code, status_code=502)


class ContextError(RagError):
    def __init__(self, message: str, *, code: str = "context_invalid") -> None:
        super().__init__(message, code=code, status_code=400)


class RetrievalError(RagError):
    def __init__(
        self,
        message: str,
        *,
        code: str = "retrieval_failed",
        status_code: int = 400,
    ) -> None:
        super().__init__(message, code=code, status_code=status_code)
