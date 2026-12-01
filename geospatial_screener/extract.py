"""Text extraction for every supported file format, with a content-hash cache.

Design rule: never raise to the caller. A failure becomes quality="error"/"needs_ocr"
so the candidate lands on the Needs-Review list instead of being silently scored as empty.
"""
from __future__ import annotations

import csv
import html.parser
import io
import json
import logging
import re
import shutil
import subprocess
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from .models import Document

EXTRACTOR_VERSION = 4
logging.getLogger("pypdf").setLevel(logging.ERROR)

MAX_PDF_PAGES = 40            # journal articles/theses are skimmed, not read in full
MIN_CHARS_PER_PAGE = 60       # below this average a PDF is probably scanned
MIN_TEXT_CHARS = 120

SUPPORTED = {".pdf", ".docx", ".doc", ".txt", ".md", ".rtf", ".html", ".htm", ".odt",
             ".xlsx", ".csv", ".pptx", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"}


# --------------------------------------------------------------------------- helpers
def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"(?<=[A-Za-z])\ufffd(?=[A-Za-z])", "'", text)      # broken apostrophes (Master\ufffds)
    text = text.replace("\ufffd", "-")                                  # broken dashes / bullets
    text = text.replace("\x00", " ").replace("\u00a0", " ").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"[\u2022\u25cf\u25aa\u2023\u25e6\uf0b7\uf0a7\uf076]", "•", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, UnicodeError):
            continue
    return data.decode("utf-8", errors="replace")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


# --------------------------------------------------------------------------- OCR (optional)
def ocr_available() -> bool:
    try:
        import pytesseract  # noqa: F401
        from PIL import Image  # noqa: F401
    except Exception:
        return False
    return shutil.which("tesseract") is not None or _tesseract_windows_path() is not None


def _tesseract_windows_path() -> str | None:
    for p in (r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
        if Path(p).exists():
            return p
    return None


def _ocr_image(img) -> str:
    import pytesseract
    if shutil.which("tesseract") is None and _tesseract_windows_path():
        pytesseract.pytesseract.tesseract_cmd = _tesseract_windows_path()
    return pytesseract.image_to_string(img)


def ocr_file(path: Path, max_pages: int = 6) -> str:
    """OCR an image or a scanned PDF. Needs pytesseract + Pillow (+ pypdfium2 for PDFs)."""
    if path.suffix.lower() == ".pdf":
        import pypdfium2 as pdfium  # type: ignore
        pdf = pdfium.PdfDocument(str(path))
        out = []
        for i in range(min(len(pdf), max_pages)):
            img = pdf[i].render(scale=2.0).to_pil()
            out.append(_ocr_image(img))
        return "\n\n".join(out)
    from PIL import Image
    return _ocr_image(Image.open(path))


# --------------------------------------------------------------------------- readers
def read_pdf(path: Path) -> tuple[str, str, list[str]]:
    from pypdf import PdfReader
    warnings: list[str] = []
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception:
            raise ValueError("encrypted PDF (password required)")
    pages = reader.pages
    n = len(pages)
    if n > MAX_PDF_PAGES:
        warnings.append(f"{n} pages; only the first {MAX_PDF_PAGES} were read")
    parts = []
    for i, page in enumerate(pages):
        if i >= MAX_PDF_PAGES:
            break
        try:
            parts.append(page.extract_text() or "")
        except Exception as e:  # one bad page must not kill the file
            warnings.append(f"page {i + 1} unreadable: {type(e).__name__}")
    text = "\n\n".join(parts)
    avg = len(text.strip()) / max(1, min(n, MAX_PDF_PAGES))
    if avg < MIN_CHARS_PER_PAGE:
        warnings.append("very little text layer (likely scanned)")
    return text, "pdf", warnings


def _runs_text(el) -> str:
    out = []
    for ch in el:
        t = _local(ch.tag)
        if t == "t":
            out.append(ch.text or "")
        elif t in ("tab", "ptab"):
            out.append(" ")
        elif t in ("br", "cr"):
            out.append("\n")
        elif t == "p":
            continue          # nested paragraph (text box): yielded separately
        else:
            out.append(_runs_text(ch))
    return "".join(out)


def _paras(el):
    for ch in el:
        t = _local(ch.tag)
        if t == "Fallback":   # mc:AlternateContent duplicates text boxes
            continue
        if t == "p":
            yield _runs_text(ch)
        yield from _paras(ch)


def read_docx(path: Path) -> tuple[str, str, list[str]]:
    lines: list[str] = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        order = sorted(n for n in names if re.match(r"word/header\d*\.xml$", n))
        order += ["word/document.xml"]
        order += sorted(n for n in names if re.match(r"word/(footer|footnotes|endnotes)\d*\.xml$", n))
        for n in order:
            if n not in names:
                continue
            root = ET.fromstring(z.read(n))
            lines.extend(_paras(root))
    return "\n".join(lines), "docx", []


def read_doc(path: Path) -> tuple[str, str, list[str]]:
    data = path.read_bytes()
    if data[:2] == b"PK":
        return read_docx(path)
    if data[:5] == b"{\\rtf":
        return read_rtf_bytes(data), "rtf", ["legacy .doc was actually RTF"]
    if data[:100].lstrip().lower().startswith((b"<html", b"<!doctype")):
        return _html_to_text(_decode(data)), "html", ["legacy .doc was actually HTML"]
    aw = shutil.which("antiword")
    if aw:
        try:
            r = subprocess.run([aw, "-m", "UTF-8.txt", str(path)], capture_output=True, timeout=60)
            txt = r.stdout.decode("utf-8", errors="replace")
            if len(txt.strip()) > 50:
                return txt, "doc/antiword", []
        except Exception:
            pass
    # Fallback: recover text runs from the binary. Good enough to score, flagged as low quality.
    ascii_runs = re.findall(rb"[\x20-\x7e\r\n\t]{6,}", data)
    utf16_runs = re.findall(rb"(?:[\x20-\x7e]\x00){6,}", data)
    a = "\n".join(r.decode("latin-1") for r in ascii_runs)
    u = "\n".join(r.decode("utf-16le", errors="ignore") for r in utf16_runs)
    return (u if len(u) > len(a) else a), "doc/recovered", ["legacy .doc: text recovered heuristically (install antiword for best results)"]


def read_rtf_bytes(data: bytes) -> str:
    s = data.decode("latin-1")
    s = re.sub(r"\{\\\*[^{}]*\}", "", s)
    s = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: bytes.fromhex(m.group(1)).decode("cp1252", "replace"), s)
    s = re.sub(r"\\par[d]?", "\n", s)
    s = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", s)
    return re.sub(r"[{}]", "", s)


class _HTMLText(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.out, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        if tag in ("p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4"):
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.out.append(data)


def _html_to_text(s: str) -> str:
    p = _HTMLText()
    p.feed(s)
    return "".join(p.out)


def read_odt(path: Path) -> tuple[str, str, list[str]]:
    with zipfile.ZipFile(path) as z:
        xml = z.read("content.xml").decode("utf-8", "replace")
    xml = re.sub(r"</text:(p|h)>", "\n", xml)
    return re.sub(r"<[^>]+>", "", xml), "odt", []


def read_pptx(path: Path) -> tuple[str, str, list[str]]:
    out = []
    with zipfile.ZipFile(path) as z:
        slides = sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                        key=lambda n: int(re.findall(r"\d+", n)[0]))
        for n in slides:
            root = ET.fromstring(z.read(n))
            out.append(" ".join(t.text or "" for t in root.iter() if _local(t.tag) == "t"))
    return "\n\n".join(out), "pptx", []


def read_xlsx(path: Path) -> tuple[str, str, list[str]]:
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets[:5]:
        for row in ws.iter_rows(values_only=True, max_row=500):
            vals = [str(v) for v in row if v not in (None, "")]
            if vals:
                out.append(" | ".join(vals))
    return "\n".join(out), "xlsx", []


def read_csv(path: Path) -> tuple[str, str, list[str]]:
    rows = csv.reader(io.StringIO(_decode(path.read_bytes())))
    return "\n".join(" | ".join(r) for _, r in zip(range(500), rows)), "csv", []


READERS = {
    ".pdf": read_pdf, ".docx": read_docx, ".doc": read_doc, ".odt": read_odt, ".pptx": read_pptx,
    ".xlsx": read_xlsx, ".csv": read_csv,
    ".txt": lambda p: (_decode(p.read_bytes()), "text", []),
    ".md": lambda p: (_decode(p.read_bytes()), "text", []),
    ".rtf": lambda p: (read_rtf_bytes(p.read_bytes()), "rtf", []),
    ".html": lambda p: (_html_to_text(_decode(p.read_bytes())), "html", []),
    ".htm": lambda p: (_html_to_text(_decode(p.read_bytes())), "html", []),
}


# --------------------------------------------------------------------------- orchestration
def extract_document(doc: Document, cache_dir: Path | None, use_ocr: bool = True) -> Document:
    cache_file = cache_dir / f"{doc.sha}.v{EXTRACTOR_VERSION}.json" if cache_dir else None
    if cache_file and cache_file.exists():
        try:
            c = json.loads(cache_file.read_text(encoding="utf-8"))
            doc.text, doc.method, doc.quality = c["text"], c["method"], c["quality"]
            doc.warnings, doc.error = c["warnings"], c.get("error")
            return doc
        except Exception:
            pass  # corrupt cache entry: re-extract

    ext = doc.path.suffix.lower()
    text, method, warnings, error = "", "", [], None
    try:
        if ext in IMAGE_EXT:
            method = "image"
        elif ext in READERS:
            text, method, warnings = READERS[ext](doc.path)
        else:
            doc.quality, doc.error = "unsupported", f"unsupported file type {ext or '(none)'}"
            return doc
    except Exception as e:
        error = f"{type(e).__name__}: {e}"

    text = clean_text(text)
    quality = "ok"
    if error:
        quality = "error"
    elif len(text) < MIN_TEXT_CHARS or any("scanned" in w for w in warnings):
        quality = "needs_ocr" if (ext == ".pdf" or ext in IMAGE_EXT) else "empty"

    if quality in ("needs_ocr", "error") and use_ocr and (ext == ".pdf" or ext in IMAGE_EXT) and ocr_available():
        try:
            ocr_text = clean_text(ocr_file(doc.path))
            if len(ocr_text) >= MIN_TEXT_CHARS:
                text, method, quality, error = ocr_text, method + "+ocr", "low", None
                warnings.append("text recovered with OCR; verify quality")
        except Exception as e:
            warnings.append(f"OCR failed: {type(e).__name__}: {e}")
    elif quality == "needs_ocr" and not ocr_available():
        warnings.append("OCR not installed: file needs manual review (see TUTORIAL: OCR)")
    if method == "doc/recovered" and quality == "ok":
        quality = "low"

    doc.text, doc.method, doc.quality, doc.warnings, doc.error = text, method, quality, warnings, error
    if cache_file:
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps({"text": text, "method": method, "quality": quality,
                                              "warnings": warnings, "error": error}), encoding="utf-8")
        except OSError:
            pass
    return doc
