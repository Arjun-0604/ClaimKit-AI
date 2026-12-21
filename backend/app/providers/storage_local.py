"""Private local file storage. Files live under DATA_DIR/uploads and are only served through authenticated API routes."""
from __future__ import annotations

from pathlib import Path

from app.core.config import settings
from app.core.security import safe_filename


class LocalStorage:
    name = "local"

    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or settings.upload_dir).resolve()

    def save(self, user_id: str, case_id: str, doc_id: str, filename: str, data: bytes) -> str:
        key = f"{_clean(user_id)}/{_clean(case_id)}/{doc_id}_{safe_filename(filename)}"
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def load(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        try:
            self._path(key).unlink()
        except FileNotFoundError:
            pass

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root not in path.parents:  # blocks path traversal
            raise ValueError("invalid storage key")
        return path


def _clean(part: str) -> str:
    return "".join(c for c in part if c.isalnum() or c in "-_") or "x"
