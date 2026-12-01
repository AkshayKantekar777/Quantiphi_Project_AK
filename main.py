from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import articles, assistant, health, users
from app.core.config import settings
from app.database import close_database, connect_database


@asynccontextmanager
async def lifespan(_: FastAPI):
    connect_database()
    try:
        yield
    finally:
        close_database()


app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(health.router)
app.include_router(articles.router)
app.include_router(users.router)
app.include_router(assistant.router)

static_directory = Path(__file__).resolve().parents[1] / "static"
if static_directory.is_dir():
    app.mount("/", StaticFiles(directory=static_directory, html=True), name="frontend")
