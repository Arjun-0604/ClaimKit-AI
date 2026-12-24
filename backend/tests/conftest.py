import os
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="claimkit-tests-")
os.environ["DATA_DIR"] = _TMP
os.environ["DB_PROVIDER"] = "json"
os.environ["STORAGE_PROVIDER"] = "local"
os.environ["SUPABASE_JWT_SECRET"] = ""
os.environ["ALLOW_DEMO_MODE"] = "true"
os.environ["AI_PROVIDER"] = "rules"
os.environ["OCR_PROVIDER"] = "none"  # tests must not depend on a local Tesseract install

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db.store import JsonRepository, set_repo  # noqa: E402
from app.main import app  # noqa: E402
from app.models.schemas import DocType, Document  # noqa: E402
from app.services.classification import classify_document  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "sample_documents" / "demo_case"
CONSISTENT = ROOT / "sample_documents" / "consistent_case"


@pytest.fixture(autouse=True)
def fresh_repo(tmp_path):
    set_repo(JsonRepository(tmp_path / "store.json"))
    yield


@pytest.fixture
def client():
    return TestClient(app)


def make_doc(doc_type: DocType, text: str, name: str = "doc.pdf", case_id: str = "case_t", source: str = "pdf_text") -> Document:
    """Build an already-processed Document without needing a real PDF."""
    return Document(case_id=case_id, user_id="u", filename=name, stored_path="x", mime_type="application/pdf", size_bytes=1, sha256="0" * 64,
                    doc_type=doc_type, status="processed", pages=[text], page_count=1, text_source=source)  # type: ignore[arg-type]


@pytest.fixture
def mk():
    return make_doc


__all__ = ["make_doc", "classify_document", "DEMO", "CONSISTENT"]
