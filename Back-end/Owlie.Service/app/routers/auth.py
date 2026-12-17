"""Auth router — Supabase-based login/register."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, EmailStr
from supabase import create_client

from app.core.config import get_settings

router = APIRouter()
settings = get_settings()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    display_name: str | None = None


class AuthResponse(BaseModel):
    access_token: str
    refresh_token: str | None = None
    user_id: str | None = None


@router.post("/auth/register", response_model=AuthResponse)
async def register(req: RegisterRequest):
    """Register a new user via Supabase Auth."""
    sb = create_client(settings.supabase_url, settings.supabase_publishable_key)
    try:
        result = sb.auth.sign_up({
            "email": req.email,
            "password": req.password,
            "options": {"data": {"display_name": req.display_name}},
        })
    except Exception as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))

    if result.user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Registration failed")

    return AuthResponse(
        access_token=result.session.access_token,
        refresh_token=result.session.refresh_token,
        user_id=str(result.user.id),
    )


@router.post("/auth/login", response_model=AuthResponse)
async def login(req: LoginRequest):
    """Login via Supabase Auth."""
    sb = create_client(settings.supabase_url, settings.supabase_publishable_key)
    try:
        result = sb.auth.sign_in_with_password({
            "email": req.email,
            "password": req.password,
        })
    except Exception as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Invalid credentials: {e}")

    if result.user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")

    return AuthResponse(
        access_token=result.session.access_token,
        refresh_token=result.session.refresh_token,
        user_id=str(result.user.id),
    )


@router.post("/auth/oauth/google")
async def google_oauth(code: str):
    """Exchange Google OAuth code for Supabase session."""
    sb = create_client(settings.supabase_url, settings.supabase_publishable_key)
    try:
        result = sb.auth.exchange_code_for_session(code)
    except Exception as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))

    return AuthResponse(
        access_token=result.session.access_token,
        refresh_token=result.session.refresh_token,
        user_id=str(result.user.id),
    )
