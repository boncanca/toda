from fastapi import FastAPI

from config.settings import Settings
from routes.api import api_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(title=settings.app_name, version="0.1.0")
    app.include_router(api_router(settings.app_name))
    return app


app = create_app()
