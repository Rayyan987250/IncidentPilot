from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.api.router import api_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.observability.phoenix import configure_phoenix


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    configure_phoenix(settings)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="IncidentPilot",
        description="Agentic SRE incident investigation system (bootstrap)",
        version=__version__,
        lifespan=lifespan,
    )
    register_exception_handlers(application)
    application.include_router(api_router)
    application.state.settings = settings
    return application


app = create_app()
