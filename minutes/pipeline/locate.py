"""Find where a passage sits on a PDF page, and draw a page as an image."""
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

import pymupdf

RENDER_DPI = 150
MIN_RUN = 3  # shortest run of matching words that counts as "the same text"


@dataclass(frozen=True)
class Layout:
    """Highlight boxes as CSS `style` strings, in percent of the page size."""

    width: float
    height: float
    passage: list
    terms: list

    @property
    def ratio(self):
        return f"{self.width:.2f} / {self.height:.2f}"


def _norm(text):
    return re.sub(r"\W+", "", text.casefold())


def _style(box, width, height):
    x0, y0, x1, y1 = box
    return (
        f"left:{x0 / width * 100:.3f}%;top:{y0 / height * 100:.3f}%;"
        f"width:{(x1 - x0) / width * 100:.3f}%;height:{(y1 - y0) / height * 100:.3f}%"
    )


def _lines(words, indexes):
    """One box per text line, so a passage reads as a ragged block, not one big rectangle."""
    boxes = {}
    for i in indexes:
        x0, y0, x1, y1, _, block, line, _ = words[i]
        key = (block, line)
        old = boxes.get(key)
        boxes[key] = (x0, y0, x1, y1) if old is None else (
            min(old[0], x0), min(old[1], y0), max(old[2], x1), max(old[3], y1)
        )
    return list(boxes.values())


def locate_many(path, wanted, pattern=None):
    """wanted: [(page_number, passage_text)] -> {page_number: Layout}.

    Pages read by OCR have no word boxes in the file, so they get a Layout without
    highlights and the page is still shown.
    """
    layouts = {}
    with pymupdf.open(path) as pdf:
        for number, passage in wanted:
            if not 1 <= number <= len(pdf):
                continue
            page = pdf[number - 1]
            width, height = page.rect.width, page.rect.height
            words = page.get_text("words")
            page_tokens = [(i, _norm(w[4])) for i, w in enumerate(words)]
            page_tokens = [(i, t) for i, t in page_tokens if t]
            wanted_tokens = [t for t in map(_norm, passage.split()) if t]

            inside = []
            if page_tokens and wanted_tokens:
                matcher = SequenceMatcher(
                    None, [t for _, t in page_tokens], wanted_tokens, autojunk=False
                )
                floor = min(MIN_RUN, len(wanted_tokens))
                for block in matcher.get_matching_blocks():
                    if block.size >= floor:
                        inside += [page_tokens[k][0] for k in range(block.a, block.a + block.size)]

            hits = [i for i in inside if pattern and pattern.search(words[i][4])]
            layouts[number] = Layout(
                width,
                height,
                [_style(b, width, height) for b in _lines(words, inside)],
                [_style(words[i][:4], width, height) for i in hits],
            )
    return layouts


def render_page(path, number):
    with pymupdf.open(path) as pdf:
        if not 1 <= number <= len(pdf):
            return None
        return pdf[number - 1].get_pixmap(dpi=RENDER_DPI).tobytes("png")
