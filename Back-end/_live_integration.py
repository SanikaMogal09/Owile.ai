"""Live Phase 2 integration check (run once against real Supabase; then delete).

Exercises: DB + RLS, JWKS, disposable user, S3 presigned round-trip, and the
register -> upload-plan -> part PUT -> complete -> audit chain. Cleans up the
test user and all temp S3 objects. No secrets are printed.
"""
import asyncio
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import httpx
import psycopg2

from supabase import create_client

from app.core import storage
from app.core.config import get_settings
from app.main import app

s = get_settings()
BASE = "http://127.0.0.1:8000"  # not used; we drive app in-process

RESULTS: list[tuple[str, bool, str]] = []


def mark(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


# --- cleanup state -----------------------------------------------------------
user_id: str | None = None
admin = None
s3_to_delete: list[str] = []
completed_keys: list[str] = []


def _empty_sha() -> str:
    return hashlib.sha256(b"").hexdigest()


def delete_s3_object(key: str) -> bool:
    """Signed DELETE reusing storage's SigV4 helper (same code as initiate/complete)."""
    url, headers = storage._signed_request_url("DELETE", key, {}, _empty_sha())
    async def _do():
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.delete(url, headers=headers)
            return r.status_code
    return asyncio.run(_do()) in (200, 204)


try:
    # 1) DB connectivity + schema + RLS
    conn = psycopg2.connect(s.database_url)
    cur = conn.cursor()
    expected = [
        "profiles", "workspaces", "workspace_members", "meetings", "recordings",
        "speakers", "transcript_segments", "processing_jobs", "audit_events",
    ]
    cur.execute("select table_name from information_schema.tables where table_schema='public'")
    pub = {r[0] for r in cur.fetchall()}
    missing = [t for t in expected if t not in pub]
    mark("db.schema", not missing, f"missing: {missing}" if missing else "all 9 tables present")

    cur.execute(
        "select relname, relrowsecurity from pg_class c "
        "join pg_namespace n on n.oid=c.relnamespace "
        "where n.nspname='public' and c.relkind='r'"
    )
    rls = {r[0]: bool(r[1]) for r in cur.fetchall()}
    rls_off = [t for t in expected if not rls.get(t)]
    mark("db.rls_enabled", not rls_off, f"RLS not enabled on: {rls_off}" if rls_off else "RLS enabled on all 9")

    cur.execute("select count(*) from pg_policy where schemaname='public'")
    npol = cur.fetchone()[0]
    mark("db.policies", npol >= 9, f"{npol} RLS policies")
    conn.close()

    # 2) JWKS reachable
    async def _jwks() -> int:
        async with httpx.AsyncClient() as c:
            r = await c.get(s.supabase_jwks_url, timeout=15)
            r.raise_for_status()
            return len(r.json()["keys"])
    nkeys = asyncio.run(_jwks())
    mark("auth.jwks", nkeys >= 1, f"{nkeys} signing keys at JWKS")

    # 3) Disposable user
    admin = create_client(s.supabase_url, s.supabase_service_role_key)
    pw = secrets.token_urlsafe(24)
    email = f"owlie-live-{secrets.token_hex(6)}@example.test"
    created = admin.auth.admin.create_user({"email": email, "password": pw})
    user_id = str(created.user.id)
    admin.auth.admin.confirm_user(user_id)
    mark("user.created", bool(user_id), "disposable user created + email confirmed")

    # 4) Sign in as that user -> JWT (never printed)
    pubc = create_client(s.supabase_url, s.supabase_publishable_key)
    sess = pubc.auth.sign_in_with_password({"email": email, "password": pw})
    token = sess.session.access_token
    mark("auth.signin", bool(token), "JWT issued for disposable user")

    # 5) S3 presigned round-trip (dedicated temp object, independent of the API)
    s3_key = f"__owlie_live_test__/{secrets.token_hex(8)}.bin"
    s3_to_delete.append(s3_key)
    blob = b"owlie-live-dummy-audio" * 256  # 4096 bytes, no real meeting data
    upl = asyncio.run(storage.initiate_multipart(s3_key))
    purl = storage.presigned_part_url(s3_key, 1, upload_id=upl)
    etag = httpx.put(purl, content=blob, timeout=60)
    p1 = etag.status_code
    if p1 in (200, 204):
        etag_val = etag.headers.get("ETag", "").strip('"')
        asyncio.run(storage.complete_multipart(s3_key, upl, [{"part_number": 1, "etag": etag_val}]))
        sz = asyncio.run(storage.object_size(s3_key))
        mark("s3.roundtrip", sz == len(blob), f"uploaded+completed {sz} bytes (expected {len(blob)})")
        completed_keys.append(s3_key)
    else:
        mark("s3.roundtrip", False, f"presigned part PUT returned {p1}")

    # 6) register -> upload-plan -> part PUT -> complete -> audit (in-process app)
    from fastapi.testclient import TestClient
    with TestClient(app) as client:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        key32 = secrets.token_bytes(32)
        audio = b"owlie-live-dummy" * 512  # 8192 bytes
        data_len = len(audio)
        body = {
            "session_id": secrets.uuid4().hex.replace("-", ""),
            "title": "Live integration (dummy)",
            "source_app": "owlie-live-test",
            "started_at": now.isoformat().replace("+00:00", "Z"),
            "ended_at": (now + timedelta(seconds=30)).isoformat().replace("+00:00", "Z"),
            "tracks": [{
                "track": "system", "file": "sys.bin",
                "sample_rate": 48000, "channels": 1, "format": "pcm16le",
                "duration_ms": 30000, "size_bytes": data_len,
                "sha256": hashlib.sha256(audio).hexdigest(),
                "key": __import__("base64").b64encode(key32).decode(),
            }],
        }
        reg = client.post("/api/v1/meetings", json=body,
                          headers={"Authorization": f"Bearer {token}"})
        ok_reg = reg.status_code == 201
        meeting_id = reg.json().get("id") if ok_reg else None
        rec = reg.json()["recordings"][0] if ok_reg else {}
        rec_id, rec_path = rec.get("id"), rec.get("storage_path")
        mark("api.register_meeting", ok_reg,
             f"status={reg.status_code} meeting={bool(meeting_id)} recording={'1' if rec_id else '0'}")
        if ok_reg and rec_path:
            s3_to_delete.append(rec_path)

        # upload-plan
        plan = client.post(f"/api/v1/recordings/{rec_id}/upload-plan",
                           json={"part_size": data_len},  # -> 1 part
                           headers={"Authorization": f"Bearer {token}"})
        ok_plan = plan.status_code == 200
        mark("api.upload_plan", ok_plan, f"status={plan.status_code}")

        # put the single part
        ok_put = False
        if ok_plan:
            p = plan.json()
            upl2 = p["upload_id"]
            put_url = p["urls"]["1"]
            pr = httpx.put(put_url, content=audio, timeout=60)
            ok_put = pr.status_code in (200, 204)
            mark("api.part_put", ok_put, f"presigned part PUT status={pr.status_code}")
            if ok_put:
                etag2 = pr.headers.get("ETag", "").strip('"')
                comp = client.post(f"/api/v1/recordings/{rec_id}/complete",
                                   json={"upload_id": upl2, "etags": {"1": etag2}},
                                   headers={"Authorization": f"Bearer {token}"})
                ok_comp = comp.status_code == 200
                mark("api.complete", ok_comp, f"status={comp.status_code} {comp.json() if ok_comp else comp.text[:120]}")
                if ok_comp:
                    completed_keys.append(rec_path)

        # audit record
        if rec_id:
            conn2 = psycopg2.connect(s.database_url)
            c2 = conn2.cursor()
            c2.execute(
                "select count(*) from audit_events "
                "where resource_id=%s and action='recording_upload_complete'",
                (rec_id,),
            )
            n_audit = c2.fetchone()[0]
            c2.execute("select upload_status from recordings where id=%s", (rec_id,))
            row_status = c2.fetchone()
            conn2.close()
            mark("api.audit_event", n_audit >= 1, f"{n_audit} audit rows; recording upload_status={row_status[0] if row_status else '?'}")
        else:
            mark("api.audit_event", False, "no recording id to check")

    # ---- cleanup ----
    s3_ok = True
    for k in s3_to_delete:
        if not delete_s3_object(k):
            s3_ok = False
            mark(f"cleanup.s3:{k[:40]}", False, "delete did not return 2xx")
    mark("cleanup.s3_objects", s3_ok, f"{len(s3_to_delete)} temp object(s) deleted" if s3_ok else "FAILED")

    user_ok = False
    if user_id:
        admin.auth.admin.delete_user(user_id)
        remaining = [u.id for u in admin.auth.admin.list_users()]
        user_ok = user_id not in remaining
        mark("cleanup.user", user_ok, "disposable user deleted + confirmed absent")
    else:
        mark("cleanup.user", False, "no user to delete")

except Exception as e:  # stop and report exact error (no risky workarounds)
    import traceback
    print(f"\n[ERROR] {type(e).__name__}: {e}")
    traceback.print_exc()
    # best-effort cleanup even on failure
    for k in s3_to_delete:
        try:
            delete_s3_object(k)
        except Exception:
            pass
    if user_id:
        try:
            admin.auth.admin.delete_user(user_id)
        except Exception as ce:
            print(f"[ERROR] cleanup user failed: {ce}")
    raise

print("\n--- SUMMARY ---")
for name, ok, detail in RESULTS:
    print(f"{'PASS' if ok else 'FAIL':5}  {name}" + (f"  ({detail})" if detail else ""))
fails = [r for r in RESULTS if not r[1]]
print(f"\n{len(RESULTS)-len(fails)}/{len(RESULTS)} passed" + (f"  FAILURES: {[f[0] for f in fails]}" if fails else ""))
