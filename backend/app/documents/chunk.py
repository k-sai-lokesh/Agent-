"""Cut a document into passages small enough to search and to quote."""

import re

from app.documents.extract import Pages

SIZE = 1000  # characters
OVERLAP = 150  # repeated at the start of the next passage, so a sentence is not lost


def _split(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    pieces = []
    start = 0
    while start < len(text):
        end = min(start + SIZE, len(text))
        if end < len(text):
            # End at a sentence, or failing that a space, in the second half.
            cut = max(text.rfind(". ", start + SIZE // 2, end) + 1, 0)
            if cut <= start:
                cut = text.rfind(" ", start + SIZE // 2, end)
            if cut > start:
                end = cut
        pieces.append(text[start:end].strip())
        if end >= len(text):
            break
        back = text.find(" ", max(end - OVERLAP, start + 1), end)
        start = back + 1 if back != -1 else end
    return [p for p in pieces if p]


def chunks(pages: Pages) -> list[tuple[int | None, str]]:
    return [(number, piece) for number, text in pages for piece in _split(text)]
