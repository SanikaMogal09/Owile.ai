"""Real PostgreSQL with a disposable transaction and no Redis dependencies."""
import os
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import sessionmaker

from app.core.models import Meeting, ProcessingJob, Recording, Speaker, TranscriptSegment
from app.workers import jobs


@pytest.mark.skipif(os.getenv("OWLIE_TEST_POSTGRES") != "1", reason="requires test database access")
def test_job_recovery_and_publication(monkeypatch):
    engine = jobs.sessions().kw["bind"]
    with engine.connect() as connection:
        transaction = connection.begin()
        factory = sessionmaker(connection, expire_on_commit=False, join_transaction_mode="create_savepoint")
        monkeypatch.setattr(jobs, "sessions", lambda: factory)
        clock = jobs.now()
        monkeypatch.setattr(jobs, "now", lambda: clock)
        uid, mid, jid = uuid4(), uuid4(), uuid4()
        try:
            connection.execute(text("insert into auth.users(id) values (:id)"), {"id": uid})
            with factory.begin() as db:
                db.add(Meeting(id=mid, owner_id=uid, status="Processing", started_at=clock))
                db.flush()
                db.add(Recording(meeting_id=mid, track="system", format="pcm16le",
                                 storage_path=f"{uid}/probe.bin", upload_status="uploaded"))
                db.add(ProcessingJob(id=jid, meeting_id=mid, job_type="pipeline",
                                     next_attempt_at=clock))
            assert str(jid) in jobs.due_jobs()
            # Lost publish between commit and Redis. A later sweep must pick it up.
            assert str(jid) not in jobs.due_jobs()
            clock += timedelta(seconds=61)
            assert str(jid) in jobs.due_jobs()
            old, tracks = jobs.claim(jid)
            assert len(tracks) == 1 and jobs.claim(jid) is None
            assert jobs.heartbeat(old, stage="transcribing")
            clock += timedelta(minutes=4)
            recovered, _ = jobs.claim(jid)
            assert not jobs.heartbeat(old)
            jobs.finish(old, segments=[(0, 100, "stale", None)])
            jobs.finish(recovered, error="network", transient=True)
            assert jobs.claim(jid) is None
            clock += timedelta(seconds=121)
            current, _ = jobs.claim(jid)
            jobs.finish(current, segments=[(0, 200, "Hello", None)], language="en",
                        error="diarization_unavailable")
            assert jobs.saved_words(current) == [(0, 200, "Hello")]
            with factory.begin() as db:
                job = db.get(ProcessingJob, jid)
                assert job.status == "partial"
                job.status, job.retry_speakers, job.attempts = "queued", True, 0
                db.add(Speaker(meeting_id=mid, speaker_key="SPEAKER_00", display_name="Example"))
            retry, _ = jobs.claim(jid)
            jobs.finish(retry, segments=[(0, 200, "Hello", "SPEAKER_00")], language="en")
            assert jobs.claim(jid) is None
            with factory.begin() as db:
                row = db.scalars(select(TranscriptSegment).where(TranscriptSegment.meeting_id == mid)).one()
                assert db.get(Speaker, row.speaker_id).display_name == "Example"
                assert db.get(Meeting, mid).status == "Completed"
                assert db.get(ProcessingJob, jid).status == "completed"
        finally:
            transaction.rollback()
