"""Checks that run before a PDF is accepted for analysis."""

import threading
from pathlib import Path

import pymupdf

# PyMuPDF is not safe to use from several threads at once.
MUPDF_LOCK = threading.Lock()

MIN_CHARS_ON_READABLE_PAGE = 100
MIN_READABLE_SHARE = 0.3


class PdfRejected(Exception):
    """The file can't be analysed. The message is written for the user."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def looks_like_pdf(head: bytes) -> bool:
    """The PDF marker must appear within the first 1024 bytes."""
    return b"%PDF-" in head[:1024]


def check_pdf(path: Path, max_pages: int) -> int:
    """Return the page count, or raise PdfRejected with a clear reason."""
    with path.open("rb") as file:
        if not looks_like_pdf(file.read(1024)):
            raise PdfRejected("not_pdf", "This file isn't a PDF. Choose a PDF file and try again.")

    with MUPDF_LOCK:
        try:
            document = pymupdf.open(path, filetype="pdf")
        except Exception as error:
            raise PdfRejected(
                "damaged", "This PDF can't be opened. It may be damaged. Try downloading it again."
            ) from error
        with document:
            if document.needs_pass:
                raise PdfRejected(
                    "locked", "This PDF is password-protected. Remove the password and upload it again."
                )
            pages = document.page_count
            if pages == 0:
                raise PdfRejected("damaged", "This PDF has no pages. Try downloading it again.")
            if pages > max_pages:
                raise PdfRejected(
                    "too_many_pages",
                    f"This PDF has {pages} pages. The limit is {max_pages} pages.",
                )
            readable = 0
            for page in document:
                if len("".join(page.get_text().split())) >= MIN_CHARS_ON_READABLE_PAGE:
                    readable += 1
    if readable == 0 or readable / pages < MIN_READABLE_SHARE:
        raise PdfRejected(
            "scanned",
            "This PDF looks like a scan: its pages are images with little or no readable text. "
            "Run it through a text recognition (OCR) tool, then upload the new file.",
        )
    return pages
