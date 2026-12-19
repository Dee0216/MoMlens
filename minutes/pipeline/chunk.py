"""Split page text into overlapping passages that stay within one page."""
import re
from dataclasses import dataclass

CHUNK_CHARS = 900
OVERLAP_CHARS = 150

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    page: int
    text: str


def chunk_pages(pages):
    return [Chunk(page.number, text) for page in pages for text in chunk_text(page.text)]


def chunk_text(text, size=CHUNK_CHARS, overlap=OVERLAP_CHARS):
    text = " ".join(text.split())
    pieces = [part for sentence in _SENTENCE_END.split(text) for part in _wrap(sentence, size)]

    chunks, current, length = [], [], 0
    for piece in pieces:
        cost = len(piece) + 1
        if current and length + cost > size:
            chunks.append(" ".join(current))
            current = _overlap_tail(current, overlap)
            length = sum(len(p) + 1 for p in current)
            if length + cost > size:
                current, length = [], 0
        current.append(piece)
        length += cost
    if current:
        chunks.append(" ".join(current))
    return chunks


def _wrap(sentence, size):
    if len(sentence) <= size:
        return [sentence] if sentence else []
    lines, line, length = [], [], 0
    for word in sentence.split():
        if line and length + len(word) + 1 > size:
            lines.append(" ".join(line))
            line, length = [], 0
        line.append(word)
        length += len(word) + 1
    if line:
        lines.append(" ".join(line))
    return lines


def _overlap_tail(pieces, overlap):
    tail, length = [], 0
    for piece in reversed(pieces):
        if length + len(piece) + 1 > overlap:
            break
        tail.append(piece)
        length += len(piece) + 1
    return tail[::-1]
