import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from geospatial_screener.config import load_rubric  # noqa: E402
from geospatial_screener.models import Candidate, Document  # noqa: E402


@pytest.fixture(scope="session")
def rubric():
    return load_rubric(ROOT / "config" / "profiles" / "gis_analyst.yaml")


def make_doc(name: str, text: str, doc_type: str, sha: str | None = None) -> Document:
    return Document(path=Path(name), rel=name, sha=sha or name, size=len(text), mtime=0.0,
                    text=text, method="text", quality="ok", doc_type=doc_type)


def make_candidate(docs, name="Test Person", cid="C-0001") -> Candidate:
    return Candidate(id=cid, name=name, docs=docs)


@pytest.fixture
def strong_text():
    return (ROOT / "examples" / "sample_applications" / "Priya_Raman_Resume.txt").read_text(encoding="utf-8")
