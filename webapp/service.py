"""Flask adapter: turn uploaded FileStorage objects into UploadedFile and call the shared evaluator."""
from __future__ import annotations

from pathlib import Path

from werkzeug.datastructures import FileStorage

from geospatial_screener.config import Rubric
from geospatial_screener.single import ALLOWED, Outcome, UploadedFile, UploadError, evaluate_files

__all__ = ["ALLOWED", "Outcome", "UploadError", "evaluate_upload"]


def _read(fs: FileStorage | None, slot: str) -> UploadedFile | None:
    if fs is None or not fs.filename:
        return None
    return UploadedFile(name=fs.filename, data=fs.read(), slot=slot)


def evaluate_upload(rubric: Rubric, resume: FileStorage | None, cover: FileStorage | None,
                    extras: list[FileStorage], name_override: str = "", use_llm: bool = False,
                    llm_cache: Path | None = None) -> Outcome:
    files = [f for f in [_read(resume, "resume"), _read(cover, "cover")] + [_read(e, "other") for e in extras] if f]
    return evaluate_files(rubric, files, name_override, use_llm, llm_cache)
