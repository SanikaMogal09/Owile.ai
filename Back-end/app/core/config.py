"""Configuration for Owlie.ai backend service."""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_secret_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwks_url: str = ""
    database_url: str = ""
    # Supabase Storage (S3-compatible). Bucket holds encrypted recordings;
    # uploads use short-lived signed URLs minted server-side (S3 credentials).
    storage_bucket: str = "recordings"
    s3_region: str = "ap-northeast-1"
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    # 64 hex chars (32 bytes) — AES-256-GCM wrap key for per-session keys.
    key_encryption_key: str = ""
    redis_url: str = "redis://localhost:6379/0"
    hf_token: str = ""
    whisper_model: str = "small"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    diarization_model: str = "pyannote/speaker-diarization-community-1"
    model_cache_dir: str = "/models"
    max_audio_seconds: int = 14400
    max_track_bytes: int = 2_147_483_648
    ffmpeg_timeout: int = 600
    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""
    google_project_id: str = ""

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore",
                    "hide_input_in_errors": True}


@lru_cache
def get_settings() -> Settings:
    return Settings()
