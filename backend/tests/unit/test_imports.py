def test_core_imports() -> None:
    import llama_index.core  # noqa: F401
    from llama_index.embeddings.ollama import OllamaEmbedding  # noqa: F401
    from llama_index.llms.ollama import Ollama  # noqa: F401
    from llama_index.vector_stores.postgres import PGVectorStore  # noqa: F401


def test_app_imports() -> None:
    from app.core.config import get_settings
    from app.main import create_app

    settings = get_settings()
    assert settings.ollama_chat_model
    assert create_app().title == "IncidentPilot"
