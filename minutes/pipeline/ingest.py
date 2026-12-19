import hashlib
import logging
from pathlib import Path

from django.conf import settings

from ..models import Document
from . import index
from .chunk import chunk_pages
from .extract import extract_pages

logger = logging.getLogger(__name__)


class IngestError(Exception):
    """The message is written to follow the file name, e.g. "report.pdf: isn't a PDF."."""


def ingest(meeting, upload):
    if upload.size > settings.MAX_UPLOAD_BYTES:
        raise IngestError(f"is larger than the {settings.MAX_UPLOAD_MB} MB limit.")

    upload.seek(0)
    if upload.read(5) != b"%PDF-":
        raise IngestError("isn't a PDF.")

    digest = hashlib.sha256()
    for block in upload.chunks():
        digest.update(block)
    sha256 = digest.hexdigest()
    upload.seek(0)

    duplicate = Document.objects.filter(meeting=meeting, sha256=sha256).first()
    if duplicate:
        raise IngestError(f"is already in this meeting as “{duplicate.title}”.")

    document = Document(meeting=meeting, title=Path(upload.name).stem[:255], sha256=sha256)
    document.file.save(upload.name, upload, save=False)
    try:
        pages = extract_pages(document.file.path)
        chunks = chunk_pages(pages)
        if not chunks:
            raise IngestError("has no readable text, even with OCR.")
        document.page_count = len(pages)
        document.ocr_page_count = sum(page.ocr for page in pages)
        document.chunk_count = len(chunks)
        document.save()
        index.add_chunks(document, chunks)
    except Exception as exc:
        _discard(document)
        if isinstance(exc, IngestError):
            raise
        logger.exception("Could not ingest %s", upload.name)
        raise IngestError(
            "couldn't be processed. It may be damaged or password protected. "
            "The server log has the details."
        ) from exc
    return document


def _discard(document):
    if document.pk:
        try:
            index.remove_document(document.pk)
        except Exception:
            logger.exception("Could not clear index entries for document %s", document.pk)
        document.delete()
    document.file.delete(save=False)
