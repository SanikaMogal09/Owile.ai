"""Synthetic Phase 3 checks, with no network or model downloads."""
import struct
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings
from app.core.keywrap import wrap_session_key
from app.core.models import ProcessingJob
from app.workers.audio import decrypt
from app.workers.speech import align
from conftest import make_meeting, make_recording


def test_rust_pcm_and_legacy(user, monkeypatch):
    monkeypatch.setattr(get_settings(), "key_encryption_key", "ab" * 32)
    track = make_recording(user, make_meeting(user))
    track.audio_track_metadata = {"sample_rate": 44100, "channels": 2}
    key = bytes([7]) * 32
    track.encrypted_key = wrap_session_key(key)
    fixture = bytes.fromhex("200000000000000000000000000000010000000000000001531684abb0bafbb69a9285b9480309e2c0af65c8")
    nonce = struct.pack(">IQ", 0, 1)
    legacy = fixture[:12] + nonce + AESGCM(key).encrypt(nonce, struct.pack("<hh", 2, 3), None)
    with TemporaryDirectory() as tmp:
        src, dst = Path(tmp) / "input", Path(tmp) / "output"
        for data in (fixture, legacy):
            src.write_bytes(data)
            assert decrypt(src, dst, track) == (44100, 2, 1)
            assert dst.read_bytes() == struct.pack("<hh", 2, 3)
        for bad in (b"", fixture[:-1], fixture + fixture, fixture[:-1] + b"x"):
            src.write_bytes(bad)
            with pytest.raises((InvalidTag, ValueError)):
                decrypt(src, dst, track)


def test_overlap_ties_gaps_and_order():
    turns = [(0, 110, "A"), (90, 250, "B")]
    words = [(10, 30, "Hi"), (30, 50, " there"), (90, 110, " and"),
             (110, 180, " hello"), (300, 400, "!")]
    assert align(words, turns) == [(10, 50, "Hi there", "A"), (90, 110, " and", None),
                                    (110, 180, " hello", "B"), (300, 400, "!", None)]
    assert align([], turns) == []
    assert align(words, []) == [(10, 400, "Hi there and hello!", None)]


def test_queue_only_when_both_tracks_ready(client, db, user, storage_state):
    meeting = make_meeting(user)
    tracks = [make_recording(user, meeting, track=t, upload_id=t, size=128)
              for t in ("system", "mic")]
    db.seed(meeting, *tracks)
    # The fake session returns the first row of each type.
    for i, track in enumerate(tracks):
        db.rows.remove(track)
        db.rows.insert(0, track)
        route = f"/api/v1/recordings/{track.id}"
        for _ in range(2):
            result = client.post(route + "/complete", json={"upload_id": track.track, "etags":{"1":"ok"}})
            assert result.status_code == 200
        assert client.post(route + "/upload-plan", json={"part_size": 512}).json()["upload_status"] == "uploaded"
        assert len([r for r in db.rows if isinstance(r, ProcessingJob)]) == i
    assert len(storage_state.completed) == 2
    assert meeting.status == "Processing"
    route = f"/api/v1/meetings/{meeting.id}"
    assert client.get(route + "/processing").json()["stage"] == "queued"
    assert client.post(route + "/retry").status_code == 409
    job = next(r for r in db.rows if isinstance(r, ProcessingJob))
    job.status = "partial"
    assert client.post(route + "/retry").status_code == 202
    assert job.retry_speakers
    assert client.delete(route).status_code == 204
    assert job.status == "cancelled"


@pytest.mark.parametrize("endpoint", ["processing", "speakers", "transcript", "retry"])
def test_private_processing_routes(client, db, user, endpoint):
    m = make_meeting(user)
    m.owner_id = uuid.uuid4()
    db.seed(m)
    response = client.request("POST" if endpoint == "retry" else "GET",
                              f"/api/v1/meetings/{m.id}/{endpoint}")
    assert response.status_code == 403


@pytest.mark.parametrize("scenario", ["success", "silence", "bad_tag", "network", "cancel"])
def test_worker_cleanup_and_failure_modes(monkeypatch, scenario):
    from types import SimpleNamespace
    import httpx
    from app.workers import celery_app as worker

    finished = []
    dirs = []
    job = SimpleNamespace(id=uuid.uuid4(), attempts=1, retry_speakers=False)
    track = SimpleNamespace(upload_status="uploaded")
    monkeypatch.setattr(worker.jobs, "claim", lambda _: (job, [track]))
    monkeypatch.setattr(worker.jobs, "heartbeat", lambda *a, **kw: scenario != "cancel")
    monkeypatch.setattr(worker.jobs, "finish", lambda _, **kw: finished.append(kw))

    def normalize(tracks, directory):
        dirs.append(directory)
        wav = directory / "mix.wav"
        wav.write_bytes(b"synthetic")
        if scenario == "bad_tag":
            raise InvalidTag()
        if scenario == "network":
            raise httpx.ReadTimeout("test")
        return wav, 1000

    words = [] if scenario == "silence" else [(50, 100, "One"), (500, 800, " Two")]
    monkeypatch.setattr(worker, "normalize", normalize)
    monkeypatch.setattr(worker.speech, "transcribe", lambda *_: (words, "en"))
    monkeypatch.setattr(worker.speech, "diarize", lambda _: [(0, 400, "A"), (400, 900, "B")])
    worker.process.run(str(job.id))
    assert not dirs[0].exists()
    if scenario == "cancel":
        assert not finished
    elif scenario == "network":
        assert finished[0]["transient"]
    elif scenario == "bad_tag":
        assert finished == [{"error": "invalid_recording"}]
    elif scenario == "silence":
        assert finished[0]["segments"] == []
    else:
        assert finished[0]["segments"] == [(50, 100, "One", "A"), (500, 800, " Two", "B")]
