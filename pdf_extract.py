"""Extract plain text from resume PDF (or .txt) bytes in memory."""

from __future__ import annotations

import io
from typing import Union

MIN_CHARS = 40


def extract_text_from_bytes(data: bytes, filename: str = "") -> str:
    """
    Parse file bytes → plain text.
    Supports .pdf (pypdf) and .txt. Raises ValueError on empty/unusable content.
    """
    name = (filename or "").lower()
    if not data:
        raise ValueError("Empty file.")

    if name.endswith(".txt") or _looks_like_text(data):
        text = data.decode("utf-8", errors="replace").strip()
    else:
        text = _pdf_to_text(data)

    text = _normalize(text)
    if len(text) < MIN_CHARS:
        raise ValueError(
            "Could not extract enough text. Use a text-based PDF (not a scanned image) "
            "or a .txt resume."
        )
    return text


def extract_text_from_upload(uploaded_file: Union[object, None]) -> str:
    """Streamlit UploadedFile → text."""
    if uploaded_file is None:
        raise ValueError("No file provided.")
    data = uploaded_file.getvalue()
    name = getattr(uploaded_file, "name", "") or ""
    return extract_text_from_bytes(data, name)


def _pdf_to_text(data: bytes) -> str:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"Could not read PDF: {exc}") from exc

    parts: list[str] = []
    for page in reader.pages:
        try:
            parts.append(page.extract_text() or "")
        except Exception:  # noqa: BLE001
            continue
    return "\n".join(parts).strip()


def _looks_like_text(data: bytes) -> bool:
    if data.startswith(b"%PDF"):
        return False
    sample = data[:200]
    try:
        sample.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def _normalize(text: str) -> str:
    lines = [ln.strip() for ln in text.replace("\r\n", "\n").split("\n")]
    return "\n".join(ln for ln in lines if ln).strip()
