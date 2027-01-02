"""Get the text out of an uploaded document. The file itself is not kept."""

import io
import re
import zipfile

from defusedxml import ElementTree
from pypdf import PdfReader

FILE_TYPES = ("pdf", "docx", "txt", "md")
MAX_PAGES = 300
MAX_TEXT = 500_000  # characters
MAX_DOCX_XML = 20 * 1024 * 1024  # unpacked
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class DocumentError(ValueError):
    """The file cannot be used. The message is shown to the user."""


Pages = list[tuple[int | None, str]]  # (page number where the format has pages, its text)


def _check_length(total: int) -> None:
    if total > MAX_TEXT:
        raise DocumentError(
            f"The document has more than {MAX_TEXT:,} characters of text. Split it and upload "
            "the parts you need."
        )


def _pdf(data: bytes) -> Pages:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise DocumentError("The PDF is password-protected. Remove the password first.")
        if len(reader.pages) > MAX_PAGES:
            raise DocumentError(f"The PDF has more than {MAX_PAGES} pages.")
        pages: Pages = []
        total = 0
        for number, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ""
            total += len(text)
            _check_length(total)
            pages.append((number, text))
    except DocumentError:
        raise
    except Exception as error:  # a damaged PDF can fail in many ways inside the reader
        raise DocumentError("The PDF could not be read. It may be damaged.") from error
    return pages


def _docx(data: bytes) -> Pages:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            # Checked before unpacking, so a small file cannot expand without limit.
            if archive.getinfo("word/document.xml").file_size > MAX_DOCX_XML:
                raise DocumentError("The document is too large once unpacked.")
            root = ElementTree.fromstring(archive.read("word/document.xml"))
    except DocumentError:
        raise
    except Exception as error:
        raise DocumentError("This is not a readable Word (.docx) file.") from error
    lines = []
    for paragraph in root.iter(f"{WORD}p"):
        pieces = []
        for node in paragraph.iter():
            if node.tag == f"{WORD}t":
                pieces.append(node.text or "")
            elif node.tag in (f"{WORD}tab", f"{WORD}br"):
                pieces.append(" ")
        lines.append("".join(pieces))
    text = "\n".join(lines)
    _check_length(len(text))
    return [(None, text)]


def _plain(data: bytes) -> Pages:
    if b"\x00" in data:
        raise DocumentError("This is not a plain text file.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = data.decode("cp1252")
        except UnicodeDecodeError as error:
            raise DocumentError("Save the file as UTF-8 and try again.") from error
    _check_length(len(text))
    return [(None, text)]


def _markdown(data: bytes) -> Pages:
    # Heading marks are layout, not words, and would show up in quotations.
    return [(n, re.sub(r"(?m)^[ \t]{0,3}#{1,6}[ \t]+", "", text)) for n, text in _plain(data)]


def extract(data: bytes, file_type: str) -> Pages:
    readers = {"pdf": _pdf, "docx": _docx, "txt": _plain, "md": _markdown}
    pages = [
        (number, text.replace("\x00", "").encode("utf-8", "replace").decode("utf-8"))
        for number, text in readers[file_type](data)
    ]
    if not any(text.strip() for _, text in pages):
        raise DocumentError(
            "No text was found. A scanned page is a picture, and pictures are not read."
        )
    return pages
