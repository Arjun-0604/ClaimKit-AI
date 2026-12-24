"""Central configuration. All secrets come from environment variables (.env), never from code."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (avoids an extra dependency). Existing env vars win."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(BACKEND_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # --- General ---
    app_name: str = "ClaimKit AI"
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("DATA_DIR", BACKEND_DIR / "data")))
    cors_origins: list[str] = field(
        default_factory=lambda: [o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
    )
    # --- Upload restrictions ---
    max_upload_mb: int = int(os.environ.get("MAX_UPLOAD_MB", "10"))
    allowed_extensions: tuple[str, ...] = (".pdf", ".jpg", ".jpeg", ".png")
    max_files_per_case: int = int(os.environ.get("MAX_FILES_PER_CASE", "25"))
    # --- Auth ---
    # If SUPABASE_JWT_SECRET is set, every request needs a valid Supabase access token.
    # If it is empty, the API runs in DEMO MODE with a single shared demo user (local development only).
    supabase_jwt_secret: str = os.environ.get("SUPABASE_JWT_SECRET", "")
    demo_mode_allowed: bool = _bool("ALLOW_DEMO_MODE", True)
    # --- AI provider ---
    ai_provider: str = os.environ.get("AI_PROVIDER", "rules")  # "rules" (offline) or "gemini"
    gemini_api_key: str = os.environ.get("GEMINI_API_KEY", "")
    gemini_model: str = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
    # --- OCR provider ---
    ocr_provider: str = os.environ.get("OCR_PROVIDER", "tesseract")  # "tesseract" or "none"
    # --- Database provider ---
    db_provider: str = os.environ.get("DB_PROVIDER", "json")  # "json" or "supabase"
    # --- Storage provider ---
    storage_provider: str = os.environ.get("STORAGE_PROVIDER", "local")  # "local" or "supabase"
    supabase_url: str = os.environ.get("SUPABASE_URL", "").rstrip("/")
    supabase_service_key: str = os.environ.get("SUPABASE_SERVICE_KEY", "")
    supabase_bucket: str = os.environ.get("SUPABASE_BUCKET", "case-documents")
    # --- Report fonts ---
    tamil_font_path: str = os.environ.get("TAMIL_FONT_PATH", str(BACKEND_DIR / "assets" / "fonts" / "FreeSerif.ttf"))

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def store_path(self) -> Path:
        return self.data_dir / "store.json"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


def get_settings() -> Settings:
    return Settings()


settings = get_settings()
