"""SQLAlchemy ORM models for Owlie.ai."""
from datetime import datetime
from sqlalchemy import (
    Column, String, Text, Integer, Float, Boolean, DateTime,
    ForeignKey, UniqueConstraint, CheckConstraint, Index
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship, declarative_base
import uuid

Base = declarative_base()


class Profile(Base):
    """User profile — extends Supabase Auth users."""
    __tablename__ = "profiles"

    user_id = Column(UUID(as_uuid=True), primary_key=True)
    display_name = Column(Text)
    preferences = Column(JSONB, nullable=False, server_default="{}")
    created_at = Column(DateTime, nullable=False, server_default="now()")

    meetings = relationship("Meeting", back_populates="owner", cascade="all, delete-orphan")
    audit_events = relationship("AuditEvent", back_populates="actor")


class Workspace(Base):
    """Team workspace."""
    __tablename__ = "workspaces"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(Text, nullable=False)
    owner_id = Column(UUID(as_uuid=True), ForeignKey("profiles.user_id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, nullable=False, server_default="now()")

    owner = relationship("Profile")
    members = relationship("WorkspaceMember", back_populates="workspace", cascade="all, delete-orphan")
    meetings = relationship("Meeting", back_populates="workspace")


class WorkspaceMember(Base):
    """Workspace membership with role."""
    __tablename__ = "workspace_members"

    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("profiles.user_id", ondelete="CASCADE"), primary_key=True)
    role = Column(String(20), nullable=False, server_default="member")
    created_at = Column(DateTime, nullable=False, server_default="now()")

    workspace = relationship("Workspace", back_populates="members")
    user = relationship("Profile")

    __table_args__ = (
        CheckConstraint("role in ('owner','admin','member')", name="valid_role"),
    )


class Meeting(Base):
    """Meeting session."""
    __tablename__ = "meetings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id = Column(UUID(as_uuid=True), ForeignKey("profiles.user_id", ondelete="SET NULL"))
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="SET NULL"))
    title = Column(Text)
    source_app = Column(Text)
    started_at = Column(DateTime, nullable=False)
    ended_at = Column(DateTime)
    status = Column(String(20), nullable=False, server_default="Recording")
    created_at = Column(DateTime, nullable=False, server_default="now()")

    owner = relationship("Profile", back_populates="meetings")
    workspace = relationship("Workspace", back_populates="meetings")
    recordings = relationship("Recording", back_populates="meeting", cascade="all, delete-orphan")
    speakers = relationship("Speaker", back_populates="meeting", cascade="all, delete-orphan")
    transcript_segments = relationship("TranscriptSegment", back_populates="meeting", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_meetings_owner", owner_id, started_at),
        Index("idx_meetings_workspace", workspace_id, started_at),
        CheckConstraint("status in ('Recording','Uploading','Processing','Completed','Failed')", name="valid_status"),
    )


class Recording(Base):
    """Audio recording for a meeting."""
    __tablename__ = "recordings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meeting_id = Column(UUID(as_uuid=True), ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False)
    storage_path = Column(Text, nullable=False)
    duration_seconds = Column(Integer)
    format = Column(Text)
    audio_track_metadata = Column(JSONB, nullable=False, server_default="{}")
    upload_status = Column(String(20), nullable=False, server_default="pending")
    created_at = Column(DateTime, nullable=False, server_default="now()")

    meeting = relationship("Meeting", back_populates="recordings")
    processing_jobs = relationship("ProcessingJob", back_populates="recording", cascade="all, delete-orphan")


class Speaker(Base):
    """Identified speaker in a meeting."""
    __tablename__ = "speakers"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meeting_id = Column(UUID(as_uuid=True), ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False)
    speaker_key = Column(Text, nullable=False)
    display_name = Column(Text)
    mapping_confidence = Column(Float)
    created_at = Column(DateTime, nullable=False, server_default="now()")

    meeting = relationship("Meeting", back_populates="speakers")
    transcript_segments = relationship("TranscriptSegment", back_populates="speaker")

    __table_args__ = (
        UniqueConstraint("meeting_id", "speaker_key", name="uq_speaker_per_meeting"),
        Index("idx_speakers_meeting", meeting_id),
    )


class TranscriptSegment(Base):
    """Timestamped transcript segment."""
    __tablename__ = "transcript_segments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meeting_id = Column(UUID(as_uuid=True), ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False)
    speaker_id = Column(UUID(as_uuid=True), ForeignKey("speakers.id", ondelete="SET NULL"))
    start_ms = Column(Integer, nullable=False)
    end_ms = Column(Integer, nullable=False)
    text = Column(Text, nullable=False)
    sequence_no = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, server_default="now()")

    meeting = relationship("Meeting", back_populates="transcript_segments")
    speaker = relationship("Speaker", back_populates="transcript_segments")

    __table_args__ = (
        Index("idx_transcript_segments_meeting", meeting_id, start_ms),
        CheckConstraint("start_ms <= end_ms", name="start_before_end"),
    )


class ProcessingJob(Base):
    """Background processing job."""
    __tablename__ = "processing_jobs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    recording_id = Column(UUID(as_uuid=True), ForeignKey("recordings.id", ondelete="CASCADE"), nullable=False)
    job_type = Column(String(50), nullable=False)
    status = Column(String(20), nullable=False, server_default="queued")
    attempts = Column(Integer, nullable=False, server_default="0")
    error_code = Column(Text)
    error_message = Column(Text)
    created_at = Column(DateTime, nullable=False, server_default="now()")
    updated_at = Column(DateTime, nullable=False, server_default="now()")
    completed_at = Column(DateTime)

    recording = relationship("Recording", back_populates="processing_jobs")

    __table_args__ = (
        Index("idx_processing_jobs_status", status),
    )


class AuditEvent(Base):
    """Audit log for sensitive actions."""
    __tablename__ = "audit_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_id = Column(UUID(as_uuid=True), ForeignKey("profiles.user_id", ondelete="SET NULL"))
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="SET NULL"))
    action = Column(Text, nullable=False)
    resource_type = Column(Text)
    resource_id = Column(UUID(as_uuid=True))
    metadata = Column(JSONB, nullable=False, server_default="{}")
    created_at = Column(DateTime, nullable=False, server_default="now()")

    actor = relationship("Profile", back_populates="audit_events")

    __table_args__ = (
        Index("idx_audit_events_actor", actor_id, created_at),
    )
