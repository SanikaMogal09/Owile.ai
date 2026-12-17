"""Durable state machine. Always lock meeting before job during publication."""
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from uuid import uuid4

from sqlalchemy import create_engine, delete, select, update
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.models import (AuditEvent, Meeting, ProcessingJob as Job, Recording,
                             Speaker, TranscriptSegment as Segment)

BACKOFF = (30, 120, 600)
LEASE = timedelta(minutes=3)


def now():
    return datetime.now(timezone.utc)


@lru_cache(maxsize=1)
def sessions():
    url = make_url(get_settings().database_url).set(drivername="postgresql+psycopg2")
    engine = create_engine(url, pool_pre_ping=True, hide_parameters=True,
                           connect_args={"connect_timeout": 10})
    return sessionmaker(engine, expire_on_commit=False)


def due_jobs():
    time = now()
    with sessions().begin() as db:
        jobs = db.scalars(select(Job).where(
            Job.job_type == "pipeline", Job.meeting_id.is_not(None),
            ((Job.status.in_(["queued", "retrying"])) & (Job.next_attempt_at <= time))
            | ((Job.status == "running") & (Job.lease_until < time))
        ).order_by(Job.next_attempt_at).limit(32).with_for_update(skip_locked=True)).all()
        for job in jobs:
            # Publish outside the transaction. Re-publish if the broker loses the task.
            if job.status != "running":
                job.next_attempt_at = time + timedelta(seconds=60)
        return [str(j.id) for j in jobs]


def audit(db, meeting, action):
    db.add(AuditEvent(actor_id=meeting.owner_id, resource_type="meeting",
                      resource_id=meeting.id, action=action))


def claim(job_id):
    with sessions().begin() as db:
        mid = db.scalar(select(Job.meeting_id).where(Job.id == job_id))
        if not mid:
            return None
        meeting = db.get(Meeting, mid, with_for_update=True)
        job = db.scalar(select(Job).where(Job.id == job_id, Job.job_type == "pipeline")
                        .with_for_update())
        time = now()
        if not job or job.status not in ("queued", "retrying", "running"):
            return None
        if job.status == "running" and job.lease_until > time:
            return None
        if job.status == "retrying" and job.updated_at + timedelta(seconds=BACKOFF[job.attempts-1]) > time:
            return None
        if not meeting or meeting.deleted_at or not meeting.owner_id:
            job.status = job.stage = "cancelled"
            return None
        if job.attempts > len(BACKOFF):
            job.stage = job.status = "failed"
            job.error_code = "worker_lost"
            job.completed_at = time
            meeting.status = "Failed"
            audit(db, meeting, "processing_failed")
            return None
        job.attempts += 1
        job.claim_token = uuid4()
        job.status, job.stage, job.progress = "running", "preparing", 5
        job.lease_until, job.updated_at = time + LEASE, time
        job.error_code = None
        tracks = db.scalars(select(Recording).where(Recording.meeting_id == meeting.id)).all()
        audit(db, meeting, "processing_started")
        return job, tracks


def heartbeat(job, **changes):
    with sessions().begin() as db:
        time = now()
        result = db.execute(update(Job).where(
            Job.id == job.id, Job.claim_token == job.claim_token, Job.status == "running",
            Job.lease_until > time
        ).values(updated_at=time, lease_until=time + LEASE, **changes))
        return result.rowcount == 1


def saved_words(job):
    with sessions().begin() as db:
        return db.execute(select(Segment.start_ms, Segment.end_ms, Segment.text)
                          .where(Segment.meeting_id == job.meeting_id)
                          .order_by(Segment.sequence_no)).all()


def persist(db, mid, segments):
    speakers = {s.speaker_key: s.id for s in db.scalars(
        select(Speaker).where(Speaker.meeting_id == mid))}
    for label in sorted({row[3] for row in segments if row[3] is not None}):
        if label not in speakers:
            speakers[label] = uuid4()
            db.add(Speaker(id=speakers[label], meeting_id=mid, speaker_key=label))
    db.flush()
    db.execute(delete(Segment).where(Segment.meeting_id == mid))
    db.add_all([Segment(meeting_id=mid, sequence_no=n, start_ms=a, end_ms=b,
                        text=text, speaker_id=speakers.get(label))
                for n, (a, b, text, label) in enumerate(segments)])


def finish(claimed, *, segments=None, language=None, error=None, transient=False):
    with sessions().begin() as db:
        meeting = db.get(Meeting, claimed.meeting_id, with_for_update=True)
        job = db.get(Job, claimed.id, with_for_update=True)
        time = now()
        if (not job or not meeting or meeting.deleted_at or job.status != "running"
                or job.claim_token != claimed.claim_token or job.lease_until <= time):
            return
        job.claim_token = job.lease_until = None
        job.updated_at, job.error_code = time, error
        if transient and job.attempts <= len(BACKOFF):
            job.status = job.stage = "retrying"
            job.next_attempt_at = time + timedelta(seconds=BACKOFF[job.attempts-1])
        else:
            if segments is not None:
                persist(db, meeting.id, segments)
                job.language = language
                job.progress = 100
            if error and (segments is not None or job.retry_speakers):
                job.status = "partial"
            else:
                job.status = "failed" if error else "completed"
            job.stage = job.status
            job.completed_at = time
            meeting.status = "Failed" if job.status == "failed" else "Completed"
        audit(db, meeting, "processing_" + job.status)
