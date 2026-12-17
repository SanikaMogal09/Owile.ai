"""Owlie.ai FastAPI backend — main application entry point."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.database import dispose_engine
from app.routers import auth, health, meetings, recordings, processing


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        yield
    finally:
        await dispose_engine()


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
app.include_router(meetings.router, prefix="/api/v1", tags=["meetings"])
app.include_router(recordings.router, prefix="/api/v1", tags=["recordings"])

app.include_router(processing.router, prefix="/api/v1", tags=["processing"])

# Future routers:
# from app.routers import users, meetings, recordings, upload, calendar
# app.include_router(users.router, prefix="/api/v1")
# app.include_router(meetings.router, prefix="/api/v1")
# app.include_router(recordings.router, prefix="/api/v1")
# app.include_router(upload.router, prefix="/api/v1")
# app.include_router(calendar.router, prefix="/api/v1")
