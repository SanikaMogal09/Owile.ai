"""Opt-in PostgreSQL integration check. Every database write is rolled back."""
import os
import uuid

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user
from app.core.database import dispose_engine, get_engine, get_session
from app.core.models import AuditEvent, Meeting, Profile
from app.main import app


@pytest.mark.skipif(os.getenv("OWLIE_TEST_POSTGRES") != "1", reason="requires test database access")
async def test_meeting_lifecycle_postgres(monkeypatch):
    mid = uuid.uuid4()
    owner, other = Profile(user_id=uuid.uuid4()), Profile(user_id=uuid.uuid4())
    # The Supabase schema references auth.users. Create only transaction-local identities.
    from sqlalchemy import text
    try:
        async with get_engine().connect() as connection:
            transaction = await connection.begin()
            try:
                await connection.execute(text("INSERT INTO auth.users (id) VALUES (:id)"),
                                         [{"id": owner.user_id}, {"id": other.user_id}])
                async with AsyncSession(bind=connection, expire_on_commit=False,
                                        join_transaction_mode="create_savepoint") as session:
                    monkeypatch.setitem(app.dependency_overrides, get_session, lambda: session)
                    monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: owner)
                    route = f"/api/v1/meetings/{mid}"
                    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                                base_url="http://test") as client:
                        created = await client.post("/api/v1/meetings", json={
                            "session_id": str(mid), "title": "Temporary",
                            "started_at": "2026-01-01T00:00:00Z",
                            "ended_at": "2026-01-01T00:01:00Z", "tracks": [],
                        })
                        assert created.status_code == 201
                        monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: other)
                        assert (await client.patch(route, json={"title": "Denied"})).status_code == 403
                        assert (await client.delete(route)).status_code == 403
                        monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: owner)
                        assert (await client.patch(route, json={"title": "Edited"})).status_code == 200
                        assert (await client.get(route)).json()["title"] == "Edited"
                        assert (await client.delete(route)).status_code == 204
                        assert (await client.get(route)).status_code == 404
                        assert (await client.get("/api/v1/meetings")).json() == []
                    assert (await session.get(Meeting, mid)).deleted_at is not None
                    actions = await session.scalars(select(AuditEvent.action).where(AuditEvent.resource_id == mid))
                    assert set(actions) == {"meeting_title_updated", "meeting_deleted"}
            finally:
                await transaction.rollback()
    finally:
        await dispose_engine()
