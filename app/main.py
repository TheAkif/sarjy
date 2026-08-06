"""FastAPI application entrypoint. Serves the /chat API and the static
Web Speech frontend as a single deploy.
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.chat import router as chat_router
from app.db.connection import init_db

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Sarjy", lifespan=lifespan)

app.include_router(chat_router)
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
