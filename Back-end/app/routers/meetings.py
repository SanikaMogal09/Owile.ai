"""Meetings router — session registration and status coordination."""
import base64
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user
from app.core.database import get_session
from app.core.keywrap import wrap_session_key
from app.core.models import AuditEvent, Meeting, Profile, Recording, ProcessingJob

router = APIRouter()


class TrackIn(BaseModel):
    """One capture track (system loopback or mic)."""
    track: str  # "system" | "mic"
    file: str    # "sys.bin" | "mic.bin"
    sample_rate: int = Field(ge=8000, le=192000)
    channels: int = Field(ge=1, le=8)
    format: str
    duration_ms: int
    size_bytes: int = Field(gt=0)
    sha256: str = Field(pattern="^[a-f0-9]{64}$")
    key: str     # base64-encoded raw 32-byte AES session key

class RegisterMeeting(BaseModel):
    session_id: UUID      # client-generated (same UUID as the session dir)
    title: str | None = None
    source_app: str | None = None
    started_at: str       # ISO-8601 UTC
    ended_at: str
    tracks: list[TrackIn]


class RecordingOut(BaseModel):
    id: UUID
    track: str
    storage_path: str
    upload_status: str
    size_bytes: int


class MeetingPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=255)


class JobSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    status: str
    stage: str
    progress: int
    attempts: int
    error_code: str | None
    language: str | None


async def pipeline_job(db, meeting_id, *, lock=False):
    stmt = select(ProcessingJob).where(ProcessingJob.meeting_id == meeting_id,
                                        ProcessingJob.job_type == "pipeline")
    result = await db.execute(stmt.with_for_update() if lock else stmt)
    return result.scalar_one_or_none()


class MeetingOut(BaseModel):
    processing: JobSummary | None = None
    title: str | None
    id: UUID
    status: str
    started_at: str
    ended_at: str | None
    recordings: list[RecordingOut]


@router.post("/meetings", response_model=MeetingOut, status_code=status.HTTP_201_CREATED)
async def register_meeting(
    body: RegisterMeeting,
    user: Annotated[Profile, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_session)],
):
    """Register a capture session → meeting + one recording row per track.

    Keys are wrapped with the server KMS key and stored on the recording
    rows so Phase 3 workers can decrypt without raw-key custody.
    """
    if len({t.track for t in body.tracks}) != len(body.tracks):
        raise HTTPException(422, "duplicate track")
    for t in body.tracks:
        if t.track not in ("system", "mic"):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                f"invalid track: {t.track}")

    started = datetime.fromisoformat(body.started_at.replace("Z", "+00:00"))
    ended = datetime.fromisoformat(body.ended_at.replace("Z", "+00:00"))

    meeting = Meeting(
        id=body.session_id,
        owner_id=user.user_id,
        title=body.title,
        source_app=body.source_app,
        started_at=started,
        ended_at=ended,
        status="Uploading",
    )
    db.add(meeting)

    recs = []
    for t in body.tracks:
        try:
            raw_key = base64.b64decode(t.key, validate=True)
            if len(raw_key) != 32:
                raise ValueError
        except ValueError:
            raise HTTPException(422, "invalid recording key") from None
        wrapped = wrap_session_key(raw_key)
        rec = Recording(
            meeting_id=meeting.id,
            track=t.track,
            storage_path=f"{user.user_id}/{meeting.id}-{t.track}.bin",
            format=t.format,
            duration_seconds=max(1, round(t.duration_ms / 1000)),
            audio_track_metadata={
                "sample_rate": t.sample_rate, "channels": t.channels,
            },
            encrypted_key=wrapped,
            sha256=t.sha256,
            size_bytes=t.size_bytes,
            upload_status="pending",
        )
        db.add(rec)
        recs.append(rec)
    await db.commit()
    return _meeting_out(meeting, recs)


@router.get("/meetings", response_model=list[MeetingOut])
async def list_meetings(
    user: Annotated[Profile, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_session)],
):
    """Owner's meetings, newest first (MVP: single-user scope)."""
    res = await db.execute(
        select(Meeting)
        .where(Meeting.owner_id == user.user_id, Meeting.deleted_at.is_(None))
        .order_by(Meeting.started_at.desc())
    )
    meetings = res.scalars().all()
    out = []
    for m in meetings:
        rres = await db.execute(select(Recording).where(Recording.meeting_id == m.id))
        out.append(_meeting_out(m, list(rres.scalars().all()), await pipeline_job(db, m.id)))
    return out


@router.get("/meetings/{meeting_id}", response_model=MeetingOut)
async def get_meeting(
    meeting_id: UUID,
    user: Annotated[Profile, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_session)],
):
    m = await _owned_meeting(meeting_id, user, db)
    rres = await db.execute(select(Recording).where(Recording.meeting_id == m.id))
    return _meeting_out(m, list(rres.scalars().all()), await pipeline_job(db, m.id))


def _audit_change(db: AsyncSession, meeting: Meeting, action: str) -> None:
    db.add(AuditEvent(actor_id=meeting.owner_id, workspace_id=meeting.workspace_id,
                      action=action, resource_type="meeting", resource_id=meeting.id))


@router.patch("/meetings/{meeting_id}", response_model=MeetingOut)
async def update_meeting(
    meeting_id: UUID,
    body: MeetingPatch,
    user: Annotated[Profile, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_session)],
):
    meeting = await _owned_meeting(meeting_id, user, db, lock=True)
    meeting.title = body.title
    _audit_change(db, meeting, "meeting_title_updated")
    await db.commit()
    return await get_meeting(meeting_id, user, db)


@router.delete("/meetings/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_meeting(
    meeting_id: UUID,
    user: Annotated[Profile, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_session)],
):
    meeting = await _owned_meeting(meeting_id, user, db, lock=True)
    meeting.deleted_at = datetime.now(timezone.utc)
    job = await pipeline_job(db, meeting.id, lock=True)
    if job and job.status in ("queued", "running", "retrying"):
        job.status = job.stage = "cancelled"
        job.claim_token = job.lease_until = None
        job.updated_at = job.completed_at = meeting.deleted_at
    _audit_change(db, meeting, "meeting_deleted")
    await db.commit()


async def _owned_meeting(
    meeting_id: UUID, user: Profile, db: AsyncSession, *, lock: bool = False,
) -> Meeting:
    stmt = select(Meeting).where(Meeting.id == meeting_id)
    res = await db.execute(stmt.with_for_update() if lock else stmt)
    m = res.scalar_one_or_none()
    if m is None or m.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "meeting not found")
    if m.owner_id != user.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "not your meeting")
    return m


def _meeting_out(m: Meeting, recs: list[Recording], job=None) -> MeetingOut:
    return MeetingOut(
        id=m.id,
        title=m.title,
        processing=job,
        status=m.status,
        started_at=m.started_at.isoformat().replace("+00:00", "Z"),
        ended_at=m.ended_at.isoformat().replace("+00:00", "Z") if m.ended_at else None,
        recordings=[
            RecordingOut(
                id=r.id, track=r.track, storage_path=r.storage_path,
                upload_status=r.upload_status, size_bytes=r.size_bytes or 0,
            ) for r in recs
        ],
    )
