"""Offline test fakes + fixtures: no DB, no network.

Routers are driven through FastAPI's TestClient with `get_session` and
`get_current_user` overridden, and the `storage` module's S3 calls are
monkeypatched. This lets the upload-coordination logic run without a
real Supabase or Postgres.
"""
import base64
import uuid

from fastapi.testclient import TestClient

import pytest

from app.core import storage
from app.core.database import get_session
from app.core.auth import get_current_user
from app.core.config import get_settings
from app.core.models import Meeting, Profile, Recording
from app.main import app


def _async(value):
    """Wrap a value in a resolvable coroutine (routers `await` the S3 calls)."""
    async def _run():
        return value
    return _run()


class FakeSession:
    """Just enough of an async SQLAlchemy session for the routers."""

    def __init__(self) -> None:
        self.rows: list = []
        self.added: list = []
        self.commits = 0

    def add(self, obj) -> None:
        self.added.append(obj)

    async def commit(self) -> None:
        # Promote added-but-unseeded rows into the queryable set.
        for o in self.added:
            if o not in self.rows:
                if getattr(o, "id", None) is None:
                    o.id = uuid.uuid4()  # mimic ORM default=uuid4 on flush
                self.rows.append(o)
        self.added = []
        self.commits += 1

    async def refresh(self, obj) -> None:  # no-op
        pass

    def seed(self, *objs) -> None:
        self.rows.extend(objs)

    async def execute(self, stmt):
        model = stmt.column_descriptions[0].get("entity")
        return FakeResult([r for r in self.rows if type(r) is model])


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self

    def all(self):
        return self._rows

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None

    def scalar_one(self):
        if len(self._rows) != 1:
            raise ValueError(f"expected exactly 1, got {len(self._rows)}")
        return self._rows[0]


_state = {"db": FakeSession()}


async def _override_session():
    yield _state["db"]


@pytest.fixture(autouse=True)
def _overrides():
    """Reset the fake DB and install dependency + storage overrides per test."""
    _state["db"] = FakeSession()
    app.dependency_overrides[get_session] = _override_session

    async def _user():
        return _state["user"]

    app.dependency_overrides[get_current_user] = _user

    # Monkeypatch the S3 boundary so no network/creds are touched.
    monkey = pytest.MonkeyPatch()
    state = StorageState()
    state.real_presigned_part_url = storage.presigned_part_url  # keep the original
    monkey.setattr(storage, "initiate_multipart", lambda k: _async(state.initiate(k)))
    monkey.setattr(storage, "complete_multipart", lambda *a, **k: _async(state.complete()))
    monkey.setattr(storage, "object_size", lambda k: _async(state.size(k)))
    monkey.setattr(storage, "presigned_part_url",
                   lambda k, n, upload_id="", expires=3600: state.psign(k, n))
    _state["storage"] = state
    yield
    monkey.undo()
    app.dependency_overrides.clear()


class StorageState:
    """Records S3 interactions and returns canned values."""

    def __init__(self):
        self.upload_ids = []
        self.completed = []
        self.sizes = {}

    def initiate(self, key):
        uid = f"upload-{len(self.upload_ids)}"
        self.upload_ids.append((key, uid))
        return uid

    def complete(self):
        self.completed.append(True)

    def size(self, key):
        return self.sizes.get(key, 128)

    def psign(self, key, part):
        return f"https://example.test/{key}?part={part}"

    def object_url(self, key):
        return f"https://example.test/download/{key}"


@pytest.fixture
def db() -> FakeSession:
    return _state["db"]


@pytest.fixture
def storage_state() -> StorageState:
    return _state["storage"]


@pytest.fixture
def user() -> Profile:
    u = Profile(user_id=uuid.uuid4())
    _state["user"] = u
    return u


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def make_recording(owner: Profile, meeting: Meeting, *, track="system",
                   size=256, path=None, sha=None, status="pending",
                   upload_id=None, rec_id=None) -> Recording:
    r = Recording(
        id=rec_id or uuid.uuid4(),  # explicit: fake DB never flushes defaults
        meeting_id=meeting.id,
        track=track,
        storage_path=path or f"{owner.user_id}/{meeting.id}/{track}.bin",
        format="pcm16le",
        duration_seconds=10,
        audio_track_metadata={},
        encrypted_key=None,
        upload_status=status,
        sha256=sha or "0" * 64,
        size_bytes=size,
        upload_id=upload_id,
    )
    return r


def make_meeting(owner: Profile, *, status="Uploading", session_id=None) -> Meeting:
    m = Meeting(
        id=session_id or uuid.uuid4(),
        owner_id=owner.user_id,
        title="Standup",
        source_app="zoom",
        started_at=None,  # routers read started_at off the object; set in tests
        ended_at=None,
        status=status,
    )
    # Routers serialize started_at/ended_at; give them valid datetimes.
    from datetime import datetime, timezone
    m.started_at = datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc)
    m.ended_at = datetime(2026, 12, 9, 16, 0, tzinfo=timezone.utc)
    return m
