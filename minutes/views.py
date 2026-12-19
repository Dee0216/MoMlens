import logging
from collections import namedtuple

from django.conf import settings
from django.contrib import messages
from django.db.models import Count
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .forms import UploadForm
from .models import Document, Meeting
from .pipeline import index, ingest, locate
from .templatetags.minutes_extras import term_pattern

logger = logging.getLogger(__name__)

Result = namedtuple("Result", "hit document")
Group = namedtuple("Group", "document hits")
Sheet = namedtuple("Sheet", "hit layout")


def _layouts(document, hits, query):
    """Highlight boxes for each hit page, or {} if the PDF can't be read."""
    try:
        return locate.locate_many(
            document.file.path, [(h.page, h.text) for h in hits], term_pattern(query)
        )
    except Exception:
        logger.exception("Could not locate passages in document %s", document.pk)
        return {}


def search(request):
    query = request.GET.get("q", "").strip()
    meetings = list(Meeting.objects.annotate(total=Count("documents")).filter(total__gt=0))
    selected = next((m for m in meetings if str(m.pk) == request.GET.get("meeting")), None)

    hits, error = [], None
    if query and meetings:
        try:
            hits = index.search(
                query,
                meeting_id=selected.pk if selected else None,
                limit=settings.SEARCH_RESULT_LIMIT,
            )
        except Exception:
            logger.exception("Search failed for %r", query)
            error = "Search isn't available right now. The server log has the details."

    documents = Document.objects.select_related("meeting").in_bulk({h.document_id for h in hits})
    results = [Result(h, documents[h.document_id]) for h in hits if h.document_id in documents]

    grouped = {}
    for result in results:
        grouped.setdefault(result.document.pk, Group(result.document, [])).hits.append(result.hit)
    groups = list(grouped.values())

    # One matching PDF: show just that file, each hit page with its passage highlighted.
    only = None
    if len(groups) == 1:
        document, hits = groups[0]
        hits = sorted(hits, key=lambda h: h.page)
        layouts = _layouts(document, hits, query)
        only = Group(document, [Sheet(h, layouts.get(h.page)) for h in hits])

    return render(
        request,
        "minutes/search.html",
        {
            "query": query,
            "meetings": meetings,
            "selected": selected,
            "groups": groups,
            "only": only,
            "passages": len(results),
            "error": error,
        },
    )


def document_page(request, pk, number):
    """One page of a PDF with the passage that matched the query highlighted."""
    document = get_object_or_404(Document.objects.select_related("meeting"), pk=pk)
    if not 1 <= number <= document.page_count:
        raise Http404("No such page")
    query = request.GET.get("q", "").strip()

    hits = []
    if query:
        try:
            hits = index.search(
                query, document_id=document.pk, limit=settings.SEARCH_RESULT_LIMIT
            )
        except Exception:
            logger.exception("Search failed for %r", query)
    hits.sort(key=lambda h: h.page)
    here = next((h for h in hits if h.page == number), None)
    layout = _layouts(document, [here], query).get(number) if here else None
    matched = [h.page for h in hits]
    return render(
        request,
        "minutes/page.html",
        {
            "document": document,
            "number": number,
            "query": query,
            "layout": layout,
            "matched": matched,
            "previous": max((p for p in matched if p < number), default=None),
            "next": min((p for p in matched if p > number), default=None),
        },
    )


def document_page_image(request, pk, number):
    document = get_object_or_404(Document, pk=pk)
    try:
        png = locate.render_page(document.file.path, number)
    except Exception:
        logger.exception("Could not render page %s of document %s", number, pk)
        raise Http404("Page unavailable")
    if png is None:
        raise Http404("No such page")
    response = HttpResponse(png, content_type="image/png")
    response["Cache-Control"] = "private, max-age=86400"
    return response


def upload(request):
    form = UploadForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        meeting, created = form.resolve_meeting()
        uploaded = 0
        for file in form.cleaned_data["files"]:
            try:
                ingest.ingest(meeting, file)
            except ingest.IngestError as error:
                messages.error(request, f"{file.name} {error}")
            else:
                uploaded += 1
        if created and not uploaded:
            meeting.delete()
        if uploaded:
            noun = "file" if uploaded == 1 else "files"
            messages.success(request, f"Uploaded {uploaded} {noun} to {meeting.name}.")
            return redirect("minutes:library")
    return render(request, "minutes/upload.html", {"form": form, "max_mb": settings.MAX_UPLOAD_MB})


def library(request):
    meetings = Meeting.objects.prefetch_related("documents").filter(documents__isnull=False)
    return render(request, "minutes/library.html", {"meetings": meetings.distinct()})


def document_file(request, pk):
    document = get_object_or_404(Document, pk=pk)
    return FileResponse(
        document.file.open("rb"), content_type="application/pdf", filename=f"{document.title}.pdf"
    )


@require_http_methods(["GET", "POST"])
def delete_document(request, pk):
    document = get_object_or_404(Document.objects.select_related("meeting"), pk=pk)
    if request.method == "POST":
        try:
            index.remove_document(document.pk)
        except Exception:
            logger.exception("Could not remove document %s from the index", document.pk)
            messages.error(
                request, "The search index couldn't be updated, so nothing was deleted."
            )
            return redirect("minutes:library")
        meeting, title = document.meeting, document.title
        document.file.delete(save=False)
        document.delete()
        if not meeting.documents.exists():
            meeting.delete()
        messages.success(request, f"Deleted {title}.")
        return redirect("minutes:library")
    return render(request, "minutes/confirm_delete.html", {"document": document})
