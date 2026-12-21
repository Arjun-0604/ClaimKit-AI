"""Supabase Storage provider (REST via httpx, no extra SDK). Uses the server-side service role key only.

Files live in the private bucket configured by SUPABASE_BUCKET (default: 'case-documents') under the
key layout `<user_id>/<case_id>/<doc_id>_<safe_filename>`, matching the RLS policies in database/schema.sql.
"""
from __future__ import annotations

import mimetypes
import urllib.parse

import httpx

from app.core.config import settings
from app.core.security import safe_filename


def _clean(part: str) -> str:
    return "".join(c for c in part if c.isalnum() or c in "-_") or "x"


class SupabaseStorage:
    name = "supabase"

    def __init__(
        self,
        url: str | None = None,
        service_key: str | None = None,
        bucket: str | None = None,
    ) -> None:
        self.url = (url or settings.supabase_url).rstrip("/")
        self.service_key = service_key or settings.supabase_service_key
        self.bucket = bucket or settings.supabase_bucket
        if not self.url or not self.service_key:
            raise ValueError("SUPABASE_URL and SUPABASE_SERVICE_KEY are required for SupabaseStorage")

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        h = {
            "Authorization": f"Bearer {self.service_key}",
            "apikey": self.service_key,
        }
        if content_type:
            h["Content-Type"] = content_type
        return h

    def _object_url(self, key: str) -> str:
        encoded = urllib.parse.quote(key.lstrip("/"), safe="/")
        return f"{self.url}/storage/v1/object/{self.bucket}/{encoded}"

    def save(self, user_id: str, case_id: str, doc_id: str, filename: str, data: bytes) -> str:
        key = f"{_clean(user_id)}/{_clean(case_id)}/{doc_id}_{safe_filename(filename)}"
        mime, _ = mimetypes.guess_type(filename)
        headers = {**self._headers(mime or "application/octet-stream"), "x-upsert": "true"}
        resp = httpx.post(self._object_url(key), headers=headers, content=data, timeout=60)
        resp.raise_for_status()
        return key

    def load(self, key: str) -> bytes:
        resp = httpx.get(self._object_url(key), headers=self._headers(), timeout=60)
        resp.raise_for_status()
        return resp.content

    def delete(self, key: str) -> None:
        resp = httpx.delete(self._object_url(key), headers=self._headers(), timeout=30)
        if resp.status_code not in (200, 204, 404):
            resp.raise_for_status()
