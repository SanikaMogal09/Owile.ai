"""Auth router — Supabase-based login/register."""

from fastapi import APIRouter, HTTPException, status
import httpx
from pydantic import BaseModel, EmailStr, Field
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


class GoogleExchange(BaseModel):
    code: str = Field(min_length=1, max_length=1024)
    code_verifier: str = Field(pattern=r"^[A-Za-z0-9._~-]{43,128}$")


class DesktopSession(BaseModel):
    email: str
    access_token: str


@router.get("/auth/oauth/google")
def google_config():
    """The desktop constructs the PKCE authorization URL with its own challenge."""
    return {"supabase_url": settings.supabase_url}


@router.post("/auth/oauth/google", response_model=DesktopSession)
async def google_oauth(req: GoogleExchange):
    """Redeem a single-use Supabase code. Keep both inputs out of access logs."""
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                settings.supabase_url.rstrip("/") + "/auth/v1/token?grant_type=pkce",
                headers={"apikey": settings.supabase_publishable_key},
                json={"auth_code": req.code, "code_verifier": req.code_verifier},
            )
        if 400 <= response.status_code < 500:
            raise HTTPException(400, "Google sign-in was declined or expired.")
        response.raise_for_status()
        data = response.json()
        email = data["user"]["email"]
        token = data["access_token"]
        if not isinstance(email, str) or not email or not isinstance(token, str) or not token:
            raise ValueError
        return DesktopSession(email=email, access_token=token)
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise HTTPException(502, "Google sign-in is unavailable.") from None
