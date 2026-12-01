"""Find applicant files, hash them, drop exact duplicates, safely unpack zip uploads."""
from __future__ import annotations

import hashlib
import re
import zipfile
from pathlib import Path

from .extract import SUPPORTED
from .models import Document

MAX_ZIP_BYTES = 200 * 1024 * 1024
MAX_ZIP_FILES = 200
SKIP_NAMES = {"desktop.ini", "thumbs.db", ".ds_store"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def safe_unzip(zpath: Path, dest: Path) -> list[Path]:
    """Extract supported files from a zip, guarding against zip-slip and zip bombs."""
    out: list[Path] = []
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zpath) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        if len(infos) > MAX_ZIP_FILES or sum(i.file_size for i in infos) > MAX_ZIP_BYTES:
            raise ValueError("zip too large or has too many files; skipped")
        for i in infos:
            name = Path(i.filename).name            # flatten: drops any ../ or absolute path
            if not name or name.lower() in SKIP_NAMES or name.startswith("."):
                continue
            if Path(name).suffix.lower() not in SUPPORTED:
                continue
            target = dest / name
            n = 1
            while target.exists():
                target = dest / f"{Path(name).stem}_{n}{Path(name).suffix}"
                n += 1
            with z.open(i) as src, target.open("wb") as dst:
                dst.write(src.read(MAX_ZIP_BYTES))
            out.append(target)
    return out


def discover(input_dir: Path, output_dir: Path, project_root: Path | None = None
             ) -> tuple[list[Document], list[Document], list[str]]:
    """Return (unique documents, duplicate documents, notes)."""
    input_dir = input_dir.resolve()
    output_dir = output_dir.resolve()
    notes: list[str] = []
    skip_dirs = [output_dir.resolve()]
    if project_root and not _inside(input_dir, project_root):
        skip_dirs.append(project_root.resolve())      # scanning a parent folder: never read the tool's own files

    found: list[tuple[Path, str, str | None]] = []   # (path, origin, hint)
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file() or p.name.lower() in SKIP_NAMES or p.name.startswith(("~$", ".")):
            continue
        if any(_inside(p, d) for d in skip_dirs):
            continue
        if any(part.startswith(".") for part in p.relative_to(input_dir).parts[:-1]):
            continue
        rel_parts = p.relative_to(input_dir).parts
        hint = rel_parts[0] if len(rel_parts) > 1 else None
        found.append((p, "file", hint))

    expanded: list[tuple[Path, str, str | None]] = []
    for p, origin, hint in found:
        if p.suffix.lower() == ".zip":
            try:
                dest = output_dir / "cache" / "unzipped" / sha256_file(p)[:16]
                members = safe_unzip(p, dest)
                notes.append(f"{p.name}: unpacked {len(members)} file(s)")
                for m in members:
                    expanded.append((m, "zip", f"zip:{p.stem}"))
            except Exception as e:
                notes.append(f"{p.name}: could not unpack ({e})")
        else:
            expanded.append((p, origin, hint))

    docs: list[Document] = []
    dups: list[Document] = []
    seen: dict[str, Document] = {}

    def prefer(a: Document, b: Document) -> Document:
        """Keep the cleaner filename of two identical files (no '(1)', shorter)."""
        score = lambda d: (bool(re.search(r"\(\d+\)|copy", d.filename, re.I)), len(d.filename))
        return a if score(a) <= score(b) else b

    for p, origin, hint in expanded:
        try:
            st = p.stat()
            rel = str(p.resolve().relative_to(input_dir)) if _inside(p, input_dir) else (f"{hint[4:]}.zip!/{p.name}" if hint else p.name)
            doc = Document(path=p, rel=rel, sha=sha256_file(p), size=st.st_size, mtime=st.st_mtime,
                           origin=origin, group_hint=hint)
        except OSError as e:
            notes.append(f"{p.name}: unreadable ({e})")
            continue
        if doc.sha in seen:
            keep = prefer(seen[doc.sha], doc)
            drop = doc if keep is seen[doc.sha] else seen[doc.sha]
            drop.duplicate_of = keep.rel
            dups.append(drop)
            if keep is doc:
                docs[docs.index(seen[doc.sha])] = doc
            seen[doc.sha] = keep
        else:
            seen[doc.sha] = doc
            docs.append(doc)
    return docs, dups, notes
