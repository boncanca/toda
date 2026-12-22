from fastapi import APIRouter

from apps.core.controllers import health_router


def api_router(service: str) -> APIRouter:
    router = APIRouter(prefix="/api/v1")
    router.include_router(health_router(service))
    return router
