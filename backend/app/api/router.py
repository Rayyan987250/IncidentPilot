from fastapi import APIRouter

from app.api import health, investigations

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(investigations.router)
