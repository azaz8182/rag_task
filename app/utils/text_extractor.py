from pathlib import Path

from PyPDF2 import PdfReader


class TextExtractionError(Exception):
    pass


def extract_text(file_path: Path, file_type: str) -> str:
    """Extract plain text from supported file types."""
    if file_type == ".pdf":
        return _extract_pdf(file_path)
    if file_type in {".txt", ".md", ".py"}:
        return _extract_plain_text(file_path)
    raise TextExtractionError(f"Unsupported file type: {file_type}")


def _extract_pdf(file_path: Path) -> str:
    try:
        reader = PdfReader(str(file_path))
        pages = []
        for page in reader.pages:
            text = page.extract_text()
            if text:
                pages.append(text.strip())
        content = "\n\n".join(pages).strip()
        if not content:
            raise TextExtractionError("PDF contains no extractable text")
        return content
    except TextExtractionError:
        raise
    except Exception as exc:
        raise TextExtractionError(f"Failed to parse PDF: {exc}") from exc


def _extract_plain_text(file_path: Path) -> str:
    try:
        return file_path.read_text(encoding="utf-8").strip()
    except UnicodeDecodeError:
        return file_path.read_text(encoding="latin-1").strip()
