import re
from pathlib import Path


ALLOWED_EXTENSIONS = {".pdf", ".txt"}
CHUNK_SIZE = 750
CHUNK_OVERLAP = 120


def extract_pages(path: Path) -> list[tuple[int, str]]:
    if path.suffix.lower() == ".txt":
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        pages = text.split("\f")
        return [(index + 1, page.strip()) for index, page in enumerate(pages) if page.strip()]

    try:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError
    except ImportError as error:
        raise RuntimeError("PDF support is unavailable. Install the project requirements.") from error

    try:
        reader = PdfReader(str(path))
        extracted = []
        for index, page in enumerate(reader.pages):
            text = (page.extract_text() or "").strip()
            if text:
                extracted.append((index + 1, text))
        return extracted
    except PdfReadError as error:
        raise ValueError("The PDF is damaged, encrypted, or unreadable.") from error


def split_pages(pages: list[tuple[int, str]]) -> list[dict]:
    chunks = []
    for page_number, text in pages:
        heading = ""
        for match in re.finditer(r"(?m)^\s{0,3}(?:#{1,3}\s*)?([A-Z][^\n:]{2,70})\s*$", text):
            heading = match.group(1).strip()
            break
        start = 0
        while start < len(text):
            end = min(start + CHUNK_SIZE, len(text))
            content = text[start:end].strip()
            if content:
                chunks.append(
                    {
                        "content": content,
                        "page_number": page_number,
                        "section_heading": heading,
                    }
                )
            if end == len(text):
                break
            start = end - CHUNK_OVERLAP
    return chunks
