"""Owner-only processing and meeting review endpoints."""
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user
from app.core.database import get_session
from app.core.models import AuditEvent, Profile, Speaker, TranscriptSegment
from app.routers.meetings import JobSummary, _owned_meeting, pipeline_job

router = APIRouter(prefix="/meetings/{meeting_id}")
User = Annotated[Profile, Depends(get_current_user)]
DB = Annotated[AsyncSession, Depends(get_session)]


@router.get("/processing", response_model=JobSummary)
async def processing(meeting_id: UUID, user: User, db: DB):
    meeting = await _owned_meeting(meeting_id, user, db)
    job = await pipeline_job(db, meeting_id)
    return job or JobSummary(status=meeting.status.lower(), stage="waiting_for_upload",
                             progress=0, attempts=0, language=None, error_code=None)


@router.get("/transcript")
async def transcript(meeting_id: UUID, user: User, db: DB,
                     after: int = Query(-1, ge=-1), limit: int = Query(100, ge=1, le=500)):
    await _owned_meeting(meeting_id, user, db)
    seg = TranscriptSegment
    rows = (await db.execute(select(seg.sequence_no, seg.start_ms, seg.end_ms, seg.text,
                                    seg.speaker_id).where(seg.meeting_id == meeting_id,
                                                          seg.sequence_no > after)
                             .order_by(seg.sequence_no).limit(limit + 1))).mappings().all()
    return {"segments": rows[:limit],
            "next_after": rows[limit - 1]["sequence_no"] if len(rows) > limit else None}


@router.get("/speakers")
async def speakers(meeting_id: UUID, user: User, db: DB):
    await _owned_meeting(meeting_id, user, db)
    return (await db.execute(select(Speaker.id, Speaker.speaker_key, Speaker.display_name)
                             .where(Speaker.meeting_id == meeting_id)
                             .order_by(Speaker.speaker_key))).mappings().all()


@router.post("/retry", status_code=202, response_model=JobSummary)
async def retry(meeting_id: UUID, user: User, db: DB):
    meeting = await _owned_meeting(meeting_id, user, db, lock=True)
    job = await pipeline_job(db, meeting_id, lock=True)
    if not job or job.status not in ("failed", "partial"):
        raise HTTPException(409, "Only failed or partial jobs can be retried")
    job.retry_speakers = job.retry_speakers or job.status == "partial"
    job.status = job.stage = "queued"
    job.progress = job.attempts = 0
    job.next_attempt_at = job.updated_at = datetime.now(timezone.utc)
    job.error_code = job.error_message = job.completed_at = None
    meeting.status = "Processing"
    db.add(AuditEvent(actor_id=user.user_id, action="processing_retry", resource_type="meeting",
                      resource_id=meeting_id))
    await db.commit()
    return job
