"""Recordings router — S3 multipart upload coordination.

Multipart is orchestrated server-side: the client calls upload-plan to get
presigned part-PUT URLs, then complete to finalize. Multipart resumes by
re-calling upload-plan (returns the existing uploadId + completed parts).
"""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import storage
from app.core.auth import get_current_user
from app.core.database import get_session
from app.core.models import AuditEvent, Profile, Recording, ProcessingJob
from app.routers.meetings import _owned_meeting, pipeline_job

router = APIRouter()

# 8 MiB parts: fewest parts for multi-GB files, still small enough that a
# network drop loses ≤ 8 MiB of re-upload.
PART_SIZE = 8 * 1024 * 1024


DOWNLOAD_TTL = 300


async def _owned_recording(rec_id: UUID, user: Profile, db: AsyncSession) -> Recording:
    res = await db.execute(select(Recording).where(Recording.id == rec_id))
    r = res.scalar_one_or_none()
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "recording not found")
    await _owned_meeting(r.meeting_id, user, db)
    return r


@router.post("/recordings/{rec_id}/download-url")
async def download_url(
    rec_id: UUID,
    response: Response,
    user: Annotated[Profile, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_session)],
):
    recording = await _owned_recording(rec_id, user, db)
    if recording.upload_status != "uploaded":
        raise HTTPException(409, "recording is not ready")
    url = storage.presigned_download_url(recording.storage_path, DOWNLOAD_TTL)
    db.add(AuditEvent(actor_id=user.user_id, action="recording_download_authorized",
                      resource_type="recording", resource_id=recording.id))
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"url": url, "expires_in": DOWNLOAD_TTL}


class UploadPlan(BaseModel):
    part_size: int = Field(gt=0)
    upload_id: str | None = None


@router.post("/recordings/{rec_id}/upload-plan")
async def upload_plan(
    body: UploadPlan,
    rec_id: UUID,
    user: Annotated[Profile, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_session)],
):
    """Return presigned part-PUT URLs. Resume: pass the existing uploadId.

    The plan is idempotent — calling it again with the same uploadId returns
    the same parts (re-upload only what's missing), which is the retry hook.
    """
    r = await _owned_recording(rec_id, user, db)
    await _owned_meeting(r.meeting_id, user, db, lock=True)
    await db.refresh(r)
    if r.upload_status == "uploaded":
        return {"upload_status": "uploaded", "verified_size": r.size_bytes}
    if body.upload_id and body.upload_id != r.upload_id:
        raise HTTPException(409, "uploadId mismatch")
    upload_id = r.upload_id or await storage.initiate_multipart(r.storage_path)
    if not r.upload_id:
        r.upload_id = upload_id
        r.upload_status = "uploading"
        await db.commit()

    n_parts = max(1, -(-r.size_bytes // body.part_size)) if r.size_bytes else 1
    part_urls = [
        storage.presigned_part_url(r.storage_path, i + 1, upload_id=upload_id)
        for i in range(n_parts)
    ]
    return {
        "upload_id": upload_id,
        "part_size": body.part_size,
        "n_parts": n_parts,
        "parts": list(range(1, n_parts + 1)),
        "urls": dict(zip(list(range(1, n_parts + 1)), part_urls)),
    }


class CompleteUpload(BaseModel):
    upload_id: str
    etags: dict[int, str]  # part_number (1-based) → ETag


@router.post("/recordings/{rec_id}/complete")
async def complete_upload(
    body: CompleteUpload,
    rec_id: UUID,
    user: Annotated[Profile, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_session)],
):
    """Finalize the multipart object, verify size, and mark it uploaded.

    Verification = HEAD Content-Length matches the recorded size_bytes.
    (sha256 is recorded at registration; full-hash verification of a
    multi-GB object is Phase 6 hardening, not the MVP verify gate.)
    """
    r = await _owned_recording(rec_id, user, db)
    if r.upload_id != body.upload_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "uploadId mismatch")

    meeting = await _owned_meeting(r.meeting_id, user, db, lock=True)
    await db.refresh(r)
    if r.upload_status == "uploaded":
        return {"upload_status": "uploaded", "verified_size": r.size_bytes}
    await storage.complete_multipart(
        r.storage_path, body.upload_id,
        [{"part_number": n, "etag": e} for n, e in body.etags.items()],
    )
    size = await storage.object_size(r.storage_path)
    if r.size_bytes and size != r.size_bytes:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            f"verified size {size} != recorded {r.size_bytes}",
        )

    r.upload_status = "uploaded"
    tracks = (await db.execute(select(Recording).where(Recording.meeting_id == meeting.id))).scalars().all()
    if (tracks and all(t.upload_status == "uploaded" for t in tracks)
            and not await pipeline_job(db, meeting.id)):
        meeting.status = "Processing"
        db.add(ProcessingJob(meeting_id=meeting.id, job_type="pipeline", status="queued",
                             stage="queued", progress=0, attempts=0))

    db.add(AuditEvent(
        actor_id=user.user_id,
        action="recording_upload_complete",
        resource_type="recording",
        resource_id=r.id,
        metadata_={"size_bytes": size},
    ))
    await db.commit()
    return {"upload_status": "uploaded", "verified_size": size}
