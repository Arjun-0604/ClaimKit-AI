"""Authentication and request-level security helpers."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from fastapi import Header, HTTPException, status

from app.core.config import settings

DEMO_USER_ID = "demo-user"


@dataclass(frozen=True)
class CurrentUser:
    id: str
    email: str = ""
    demo: bool = False


@lru_cache(maxsize=4)
def _jwk_client(jwks_url: str):
    import jwt

    return jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=300)


def _decode_supabase_jwt(token: str) -> dict:
    import jwt

    try:
        header = jwt.get_unverified_header(token)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token") from exc

    alg = header.get("alg")
    if alg == "ES256" and settings.supabase_url:
        jwks_url = f"{settings.supabase_url}/auth/v1/.well-known/jwks.json"
        issuer = f"{settings.supabase_url}/auth/v1"
        try:
            signing_key = _jwk_client(jwks_url).get_signing_key_from_jwt(token)
            return jwt.decode(
                token,
                signing_key.key,
                algorithms=["ES256"],
                audience="authenticated",
                issuer=issuer,
            )
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token") from exc

    if alg == "HS256" and settings.supabase_jwt_secret:
        try:
            return jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                audience="authenticated",
            )
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token") from exc

    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")


def get_current_user(authorization: str | None = Header(default=None)) -> CurrentUser:
    """Resolve the caller.

    - SUPABASE_JWT_SECRET set or demo mode disabled -> a valid Supabase access token is REQUIRED.
    - SUPABASE_JWT_SECRET empty and ALLOW_DEMO_MODE=true -> demo mode (single shared user).
    """
    if settings.supabase_jwt_secret or not settings.demo_mode_allowed:
        if not settings.supabase_jwt_secret and not settings.supabase_url:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Authentication is not configured")
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
        token = authorization.split(" ", 1)[1].strip()
        claims = _decode_supabase_jwt(token)
        sub = claims.get("sub")
        if not sub:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token has no subject")
        return CurrentUser(id=str(sub), email=str(claims.get("email", "")))
    return CurrentUser(id=DEMO_USER_ID, email="demo@claimkit.local", demo=True)


def sha256_bytes(data: bytes) -> str:
    """SHA-256 of file bytes. Proves the stored copy is unchanged since upload.
    It does NOT prove the document is authentic or genuine."""
    return hashlib.sha256(data).hexdigest()


_SAFE_NAME = re.compile(r"[^A-Za-z0-9._ -]")


def safe_filename(name: str) -> str:
    base = Path(name).name  # strip any directory components
    base = _SAFE_NAME.sub("_", base).strip(" .") or "document"
    return base[:120]


# Magic-byte checks: do not trust the extension or client-sent content type alone.
_MAGIC = {
    ".pdf": (b"%PDF-",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
}


def validate_upload(filename: str, data: bytes) -> str:
    """Return the lowercase extension if the upload is acceptable, else raise HTTPException."""
    ext = Path(filename).suffix.lower()
    if ext not in settings.allowed_extensions:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, f"File type {ext or '(none)'} is not allowed. Use PDF, JPG or PNG.")
    if not data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Empty file")
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB limit")
    if not any(data.startswith(sig) for sig in _MAGIC[ext]):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "File content does not match its extension")
    return ext
