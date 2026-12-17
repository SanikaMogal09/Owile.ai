"""Auth module — Supabase JWKS JWT validation."""
from uuid import UUID
from typing import Annotated

import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_session
from app.core.models import Profile

security = HTTPBearer(auto_error=False)
settings = get_settings()

_jwks_cache: dict = {"keys": None, "expires_at": None}


async def _get_jwks_keys():
    """Fetch and cache Supabase JWKS keys."""
    import time
    now = time.time()
    if _jwks_cache["keys"] is not None and _jwks_cache.get("expires_at", 0) > now:
        return _jwks_cache["keys"]
    async with httpx.AsyncClient() as client:
        resp = await client.get(settings.supabase_jwks_url, timeout=10)
        resp.raise_for_status()
        keys = resp.json()["keys"]
    _jwks_cache["keys"] = keys
    _jwks_cache["expires_at"] = now + 3600
    return keys


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Profile:
    """Validate Supabase JWT and return the current user's Profile."""
    if not credentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing authorization token")

    token = credentials.credentials
    try:
        keys = await _get_jwks_keys()
        payload = jwt.decode(
            token,
            keys,
            algorithms=["ES256", "RS256"],
            issuer=settings.supabase_url.rstrip("/") + "/auth/v1",
            audience="authenticated",
            options={"require_exp": True, "require_aud": True, "require_sub": True},
        )
        user_id = UUID(payload["sub"])
        if payload.get("role") != "authenticated":
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    except (JWTError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    except httpx.HTTPError as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"Auth service unreachable: {e}")

    # Upsert profile
    stmt = select(Profile).where(Profile.user_id == user_id)
    result = await session.execute(stmt)
    profile = result.scalar_one_or_none()
    if profile is None:
        profile = Profile(
            user_id=user_id,
            display_name=payload.get("user_metadata", {}).get("display_name"),
        )
        session.add(profile)
        await session.commit()
        await session.refresh(profile)
    return profile
