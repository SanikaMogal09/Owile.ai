"""Phase 2 offline tests: key custody, S3 signing, upload coordination.

No DB, no network — fakes installed by conftest.py. Run:  pytest tests/test_phase2.py
"""
import base64
import uuid

import pytest

from app.core import storage
from app.core.storage import initiate_multipart, complete_multipart
from app.core.keywrap import wrap_session_key, unwrap_session_key
from app.core.config import get_settings
from conftest import make_meeting, make_recording


# --- key custody ---------------------------------------------------------

@pytest.fixture(autouse=True)
def _kms():
    """Install a known wrap key for keywrap tests."""
    import os
    os.environ["KEY_ENCRYPTION_KEY"] = "ab" * 32
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
    os.environ.pop("KEY_ENCRYPTION_KEY", None)


def test_keywrap_roundtrip():
    key = b"\x01" * 32
    wrapped = wrap_session_key(key)
    assert base64.b64decode(wrapped) != key          # actually encrypted
    assert unwrap_session_key(wrapped) == key        # reversible
    assert wrap_session_key(key) != wrapped          # fresh nonce each wrap


def test_keywrap_rejects_bad_sizes():
    with pytest.raises(ValueError):
        wrap_session_key(b"short")
    with pytest.raises(ValueError):
        unwrap_session_key(base64.b64encode(b"tiny").decode())


# --- S3 signing ----------------------------------------------------------

def test_presigned_url_structure(monkeypatch, storage_state):
    monkeypatch.setenv("SUPABASE_URL", "https://ref123.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "svc-role")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "secret")
    monkeypatch.setenv("S3_ACCESS_KEY_ID", "example-id")
    monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "example-secret")
    monkeypatch.setenv("STORAGE_BUCKET", "recordings")
    monkeypatch.setenv("S3_REGION", "us-east-1")
    get_settings.cache_clear()

    url = storage_state.real_presigned_part_url("u1/m1/sys.bin", 3, upload_id="upl-9")
    get_settings.cache_clear()

    assert "svc-role" not in url and "secret" not in url
    assert url.startswith(
        "https://ref123.storage.supabase.co/storage/v1/s3/recordings/"
    )
    assert "/u1/m1/sys.bin?" in url
    for frag in [
        "X-Amz-Algorithm=AWS4-HMAC-SHA256",
        "X-Amz-Credential=example-id%2F",  # slash is URI-encoded per AWS rules
        "partNumber=3",
        "uploadId=upl-9",
        "X-Amz-Signature=",
    ]:
        assert frag in url, frag
    sig = url.split("X-Amz-Signature=")[1].split("&")[0]
    assert len(sig) == 64


def test_signing_key_deterministic():
    k1 = storage._derive_signing_key("secret", "20261209", "us-east-1")
    k2 = storage._derive_signing_key("secret", "20261209", "us-east-1")
    assert k1 == k2 and len(k1) == 32
    assert storage._derive_signing_key("secret", "20261210", "us-east-1") != k1


# --- meetings router ------------------------------------------------------

def _reg_body(user, meeting, rec, key=b"kk" * 16):
    return {
        "session_id": str(meeting.id),
        "title": "Standup",
        "source_app": "zoom",
        "started_at": meeting.started_at.isoformat().replace("+00:00", "Z"),
        "ended_at": meeting.ended_at.isoformat().replace("+00:00", "Z"),
        "tracks": [{
            "track": rec.track, "file": f"{rec.track}.bin",
            "sample_rate": 48000, "channels": 1, "format": "pcm16le",
            "duration_ms": 10000, "size_bytes": rec.size_bytes,
            "sha256": "0" * 64,
            "key": base64.b64encode(key).decode(),
        }],
    }


def test_register_meeting_creates_rows(user, db, client):
    m = make_meeting(user)
    r = make_recording(user, m, size=512)
    db.seed(m, r)

    resp = client.post("/api/v1/meetings", json=_reg_body(user, m, r))
    assert resp.status_code == 201, resp.text
    out = resp.json()
    assert out["id"] == str(m.id)
    assert out["status"] == "Uploading"
    assert len(out["recordings"]) == 1
    assert out["recordings"][0]["storage_path"] == f"{user.user_id}/{m.id}-system.bin"


def test_register_rejects_bad_track(user, db, client):
    m = make_meeting(user)
    r = make_recording(user, m)
    db.seed(m, r)
    body = _reg_body(user, m, r)
    body["tracks"][0]["track"] = "drone"
    resp = client.post("/api/v1/meetings", json=body)
    assert resp.status_code == 422


def test_list_meetings_scoped_to_owner(user, db, client):
    m = make_meeting(user)
    r = make_recording(user, m)
    db.seed(m, r)
    resp = client.get("/api/v1/meetings")
    assert resp.status_code == 200
    assert str(m.id) in [x["id"] for x in resp.json()]


def test_get_meeting_rejects_foreign_owner(user, db, client):
    m = make_meeting(user)
    db.seed(m)
    m.owner_id = uuid.uuid4()          # no longer this user's
    resp = client.get(f"/api/v1/meetings/{m.id}")
    assert resp.status_code == 403


# --- recordings router ----------------------------------------------------

def test_upload_plan_and_complete(user, db, client, storage_state):
    m = make_meeting(user)
    r = make_recording(user, m, size=1024, upload_id="upl-0", status="uploading")
    db.seed(m, r)
    storage_state.sizes[r.storage_path] = 1024

    plan = client.post(
        f"/api/v1/recordings/{r.id}/upload-plan",
        json={"part_size": 512, "upload_id": "upl-0"},
    )
    assert plan.status_code == 200, plan.text
    p = plan.json()
    assert p["n_parts"] == 2
    assert p["urls"]["1"].startswith("https://example.test/")

    done = client.post(
        f"/api/v1/recordings/{r.id}/complete",
        json={"upload_id": "upl-0", "etags": {"1": "e1", "2": "e2"}},
    )
    assert done.status_code == 200, done.text
    assert done.json()["upload_status"] == "uploaded"
    assert storage_state.completed       # S3 complete was called


def test_upload_plan_without_id_initiates(user, db, client, storage_state):
    m = make_meeting(user)
    r = make_recording(user, m, size=1024)
    db.seed(m, r)

    p = client.post(
        f"/api/v1/recordings/{r.id}/upload-plan",
        json={"part_size": 512},
    ).json()
    assert p["n_parts"] == 2
    assert p["upload_id"].startswith("upload-")   # fresh, from initiate
    assert len(storage_state.upload_ids) == 1


def test_upload_complete_size_mismatch_fails(user, db, client, storage_state):
    m = make_meeting(user)
    r = make_recording(user, m, size=1024, upload_id="upl-0")
    db.seed(m, r)
    storage_state.sizes[r.storage_path] = 999      # fewer bytes than recorded

    resp = client.post(
        f"/api/v1/recordings/{r.id}/complete",
        json={"upload_id": "upl-0", "etags": {"1": "e1"}},
    )
    assert resp.status_code == 502


def test_upload_rejects_foreign_owner(user, db, client):
    m = make_meeting(user)
    r = make_recording(user, m, size=1024, upload_id="upl-0")
    db.seed(m, r)
    m.owner_id = uuid.uuid4()          # steal the meeting from ourselves

    resp = client.post(
        f"/api/v1/recordings/{r.id}/upload-plan",
        json={"part_size": 512, "upload_id": "upl-0"},
    )
    assert resp.status_code == 403


@pytest.mark.parametrize("access_id", ["", "svc-role", "example-secret"])
def test_reject_unsafe_s3_credentials(monkeypatch, storage_state, access_id):
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "svc-role")
    monkeypatch.setenv("S3_ACCESS_KEY_ID", access_id)
    monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "example-secret")
    with pytest.raises(ValueError, match="S3"):
        storage_state.real_presigned_part_url("test.bin", 1)


def test_settings_ignore_cli_token(monkeypatch):
    from pydantic_settings import DotEnvSettingsSource
    from app.core.config import Settings
    monkeypatch.setattr(DotEnvSettingsSource, "_read_env_files",
                        lambda self: {"supabase_access_token": "dummy"})
    assert not hasattr(Settings(), "supabase_access_token")


async def test_multipart_xml(monkeypatch):
    import httpx
    import xml.etree.ElementTree as ET
    from app.core.storage import _signed_request_url
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("S3_ACCESS_KEY_ID", "example-id")
    monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "example-secret")
    _, headers = _signed_request_url("POST", "test.bin", {"uploads": ""}, "hash")
    assert "Credential=example-id/" in headers["Authorization"]
    assert "x-amz-date" in headers["Authorization"]

    async def post(self, url, headers, content=None):
        if content:
            root = ET.fromstring(content)
            assert [e.text for e in root.findall(".//{*}ETag")] == ["a&b", "c"]
        return httpx.Response(200, request=httpx.Request("POST", url),
                              text='<Result xmlns="urn:s3"><UploadId>test</UploadId></Result>')

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    assert await initiate_multipart("test.bin") == "test"
    await complete_multipart("test.bin", "test", [
        {"part_number": 2, "etag": "c"}, {"part_number": 1, "etag": "a&b"}
    ])


def test_owner_rename_delete_and_download(user, db, client, monkeypatch):
    m = make_meeting(user)
    r = make_recording(user, m, status="uploaded")
    db.seed(m, r)
    route = f"/api/v1/meetings/{m.id}"
    download = f"/api/v1/recordings/{r.id}/download-url"
    monkeypatch.setattr(storage, "presigned_download_url",
                        lambda path, ttl: f"https://example.test/{path}?ttl={ttl}")
    for body in ({"owner_id": str(uuid.uuid4())}, {"title": "  "},
                 {"title": "abc", "status": "Completed"}):
        assert client.patch(route, json=body).status_code == 422
    assert client.patch(route, json={"title": "  Review  "}).json()["title"] == "Review"
    response = client.post(download)
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["url"] == f"https://example.test/{r.storage_path}?ttl=300"
    assert client.delete(route).status_code == 204
    assert m.deleted_at is not None
    assert client.get(route).status_code == 404
    assert client.patch(route, json={"title": "new"}).status_code == 404
    assert client.delete(route).status_code == 404
    assert client.post(download).status_code == 404
    assert [row.action for row in db.rows if hasattr(row, "action")] == [
        "meeting_title_updated", "recording_download_authorized", "meeting_deleted"
    ]


def test_foreign_changes_and_download_denied(user, db, client, monkeypatch):
    m = make_meeting(user)
    r = make_recording(user, m)
    db.seed(m, r)
    route = f"/api/v1/meetings/{m.id}"
    download = f"/api/v1/recordings/{r.id}/download-url"
    monkeypatch.setattr(storage, "presigned_download_url",
                        lambda *_: pytest.fail("unauthorized signing"))
    assert client.post(download).status_code == 409
    r.upload_status = "uploaded"
    m.owner_id = uuid.uuid4()
    assert client.patch(route, json={"title": "new"}).status_code == 403
    assert client.delete(route).status_code == 403
    assert client.post(download).status_code == 403
    assert db.commits == 0
