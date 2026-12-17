"""Owlie.ai FastAPI backend — main application entry point."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.database import get_engine
from app.routers import auth, health


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: initialize DB engine. Shutdown: dispose engine."""
    get_engine()
    yield
    engine = get_engine()
    await engine.dispose()


app = FastAPI(
    title="Owlie.ai API",
    description="AI Meeting Desktop Companion backend",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:1420",
        "http://localhost:3000",
        "http://localhost:5173",
        "tauri://localhost",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api/v1", tags=["health"])
app.include_router(auth.router, prefix="/api/v1", tags=["auth"])

# Future routers:
# from app.routers import users, meetings, recordings, upload, calendar
# app.include_router(users.router, prefix="/api/v1")
# app.include_router(meetings.router, prefix="/api/v1")
# app.include_router(recordings.router, prefix="/api/v1")
# app.include_router(upload.router, prefix="/api/v1")
# app.include_router(calendar.router, prefix="/api/v1")
