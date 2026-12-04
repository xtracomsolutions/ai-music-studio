"""Application settings, loaded from environment variables (see .env.example)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AI Music Studio API"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False

    database_url: str = "postgresql+psycopg://ams:ams@localhost:5432/ams"

    # Auth
    jwt_secret: str = Field(default="change-me-in-production-please-32b+", min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 60 * 24 * 7
    session_cookie_name: str = "ams_session"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # CORS (only needed when the frontend is not served through the same-origin proxy)
    cors_origins: list[str] = ["http://localhost:3000"]

    # Rate limiting (per client IP, per route group)
    rate_limit_auth_per_minute: int = 10
    rate_limit_default_per_minute: int = 240

    # Storage quota defaults (bytes) per plan
    free_storage_quota_bytes: int = 2 * 1024**3

    # Object storage: "local" (filesystem, for development/tests) or "s3" (S3, R2, MinIO)
    storage_backend: Literal["local", "s3"] = "local"
    local_storage_path: str = "./storage"
    s3_endpoint_url: str | None = None
    s3_region: str = "us-east-1"
    s3_bucket: str = "ams-media"
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_create_bucket: bool = False

    # Imports
    max_upload_bytes: int = 100 * 1024**2
    max_audio_duration_seconds: int = 20 * 60
    temp_dir: str | None = None  # defaults to the system temp directory
    signed_url_ttl_seconds: int = 15 * 60
    ffprobe_path: str = "ffprobe"
    ffmpeg_path: str = "ffmpeg"
    waveform_points: int = 800

    # YouTube: metadata and embeds only. With no key, the public oEmbed endpoint is used
    # (title, channel, thumbnail; no duration).
    youtube_api_key: str | None = None
    youtube_api_base: str = "https://www.googleapis.com/youtube/v3"
    youtube_oembed_url: str = "https://www.youtube.com/oembed"

    # Transcription jobs (Phase 3). Workers run `python -m app.worker`.
    worker_poll_seconds: float = 2.0
    worker_heartbeat_seconds: float = 15.0
    # A running job whose worker has not reported for this long is re-queued (or failed
    # once it has used all its attempts).
    worker_stale_after_seconds: int = 300
    job_max_attempts: int = 3
    progress_poll_seconds: float = 0.5  # how often the SSE stream checks for changes
    basic_pitch_onset_threshold: float = 0.5
    basic_pitch_frame_threshold: float = 0.3

    # Lyric transcription (Whisper). "local" runs faster-whisper in the worker (no key, audio
    # stays on your servers; the model downloads once from Hugging Face into
    # `whisper_model_dir`). "openai" sends a compressed copy of the audio to OpenAI's hosted
    # Whisper (needs `openai_api_key`). "none" turns lyric transcription off.
    lyrics_provider: Literal["local", "openai", "none"] = "local"
    whisper_model: str = "small"  # tiny, base, small, medium, large-v3 (bigger = better, slower)
    whisper_compute_type: str = "int8"
    whisper_model_dir: str | None = None
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_whisper_model: str = "whisper-1"

    # Housekeeping: expired source audio and abandoned temp files
    cleanup_interval_minutes: int = 60
    deleted_project_grace_days: int = 30

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
