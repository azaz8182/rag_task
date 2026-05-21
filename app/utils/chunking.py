"""Reusable text chunking with overlap for documents and source code."""


def chunk_text(
    text: str,
    chunk_size: int = 500,
    overlap: int = 50,
    *,
    is_code: bool = False,
) -> list[str]:
    """
    Split text into overlapping chunks.

    For code: prefer line boundaries when a chunk would otherwise split mid-line.
    For prose/PDF text: prefer paragraph breaks, then sentence boundaries.
    """
    text = text.strip()
    if not text:
        return []

    if len(text) <= chunk_size:
        return [text]

    if is_code:
        return _chunk_code(text, chunk_size, overlap)
    return _chunk_prose(text, chunk_size, overlap)


def _chunk_prose(text: str, chunk_size: int, overlap: int) -> list[str]:
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    if not paragraphs:
        paragraphs = [text]

    chunks: list[str] = []
    buffer = ""

    for para in paragraphs:
        if len(para) > chunk_size:
            if buffer:
                chunks.extend(_split_with_overlap(buffer, chunk_size, overlap))
                buffer = ""
            chunks.extend(_split_with_overlap(para, chunk_size, overlap, prefer_sentences=True))
            continue

        candidate = f"{buffer}\n\n{para}".strip() if buffer else para
        if len(candidate) <= chunk_size:
            buffer = candidate
        else:
            if buffer:
                chunks.extend(_split_with_overlap(buffer, chunk_size, overlap))
            buffer = para

    if buffer:
        chunks.extend(_split_with_overlap(buffer, chunk_size, overlap))

    return [c for c in chunks if c.strip()]


def _chunk_code(text: str, chunk_size: int, overlap: int) -> list[str]:
    lines = text.splitlines(keepends=True)
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    def flush() -> None:
        nonlocal current, current_len
        if not current:
            return
        block = "".join(current).strip()
        if block:
            if len(block) <= chunk_size:
                chunks.append(block)
            else:
                chunks.extend(_split_with_overlap(block, chunk_size, overlap))
        current = []
        current_len = 0

    for line in lines:
        line_len = len(line)
        if current_len + line_len > chunk_size and current:
            flush()
            if overlap > 0 and chunks:
                tail = chunks[-1][-overlap:]
                if tail:
                    current = [tail]
                    current_len = len(tail)
        current.append(line)
        current_len += line_len

    flush()
    return chunks if chunks else _split_with_overlap(text, chunk_size, overlap)


def _split_with_overlap(
    text: str,
    chunk_size: int,
    overlap: int,
    *,
    prefer_sentences: bool = False,
) -> list[str]:
    chunks: list[str] = []
    start = 0
    text_len = len(text)

    while start < text_len:
        end = min(start + chunk_size, text_len)
        if end < text_len and prefer_sentences:
            boundary = _find_sentence_boundary(text, start, end)
            if boundary > start:
                end = boundary

        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= text_len:
            break
        start = max(end - overlap, start + 1)

    return chunks


def _find_sentence_boundary(text: str, start: int, end: int) -> int:
    for sep in (". ", ".\n", "! ", "? ", "\n"):
        idx = text.rfind(sep, start, end)
        if idx != -1:
            return idx + len(sep)
    return end
