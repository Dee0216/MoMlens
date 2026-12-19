import os
import shutil
import tempfile
from unittest import mock

import pymupdf
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from .models import Document, Meeting
from .pipeline import locate
from .pipeline.chunk import chunk_text
from .pipeline.index import Hit
from .templatetags.minutes_extras import excerpt


def make_pdf(*pages):
    pdf = pymupdf.open()
    for text in pages:
        page = pdf.new_page()
        page.insert_textbox(pymupdf.Rect(72, 72, 520, 700), text, fontsize=11)
    data = pdf.tobytes()
    pdf.close()
    return data


SENTENCE = "The committee reviewed the propellant feed line and recorded two open actions."


class ChunkTests(SimpleTestCase):
    def test_empty_text_gives_no_chunks(self):
        self.assertEqual(chunk_text("  \n "), [])

    def test_short_text_is_one_chunk(self):
        self.assertEqual(chunk_text(SENTENCE), [SENTENCE])

    def test_long_text_respects_size_keeps_everything_and_overlaps(self):
        text = " ".join(f"Item {i} was reviewed by the committee." for i in range(200))
        chunks = chunk_text(text, size=300, overlap=60)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 300 for chunk in chunks))
        joined = " ".join(chunks)
        for i in range(200):
            self.assertIn(f"Item {i} was reviewed", joined)
        last_sentence = chunks[0][chunks[0].rfind("Item"):]
        self.assertIn(last_sentence, chunks[1])

    def test_one_very_long_sentence_is_wrapped(self):
        chunks = chunk_text("word " * 1000, size=200, overlap=0)
        self.assertTrue(all(len(chunk) <= 200 for chunk in chunks))


class ExcerptTests(SimpleTestCase):
    def test_escapes_html_and_marks_matches(self):
        text = "Budget <script>alert(1)</script> approved for the propellant review."
        html = excerpt(text, "propellant")
        self.assertIn("<mark>propellant</mark>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)

    def test_ignores_stopwords(self):
        html = excerpt("The review of the thrust chamber.", "the review")
        self.assertIn("<mark>review</mark>", html)
        self.assertNotIn("<mark>The</mark>", html)

    def test_window_centres_on_first_match(self):
        text = ("filler words " * 100) + "injector qualification complete " + ("tail " * 100)
        html = excerpt(text, "injector")
        self.assertTrue(html.startswith("…"))
        self.assertTrue(html.endswith("…"))
        self.assertIn("<mark>injector</mark>", html)


class StorageMixin:
    def setUp(self):
        super().setUp()
        self.media = tempfile.mkdtemp()
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)
        self.addCleanup(shutil.rmtree, self.media, True)


class UploadTests(StorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        for name in ("add_chunks", "remove_document"):
            patcher = mock.patch(f"minutes.pipeline.index.{name}")
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        self.url = reverse("minutes:upload")

    content = None

    def pdf(self, name="review.pdf", pages=(SENTENCE, SENTENCE)):
        if self.content is None:
            self.content = make_pdf(*pages)
        return SimpleUploadedFile(name, self.content, content_type="application/pdf")

    def test_new_meeting_is_created_and_pdf_indexed(self):
        response = self.client.post(
            self.url, {"meeting": "", "new_meeting": "  Design   Review ", "files": [self.pdf()]}
        )
        self.assertRedirects(response, reverse("minutes:library"))
        meeting = Meeting.objects.get()
        self.assertEqual(meeting.name, "Design Review")
        document = Document.objects.get()
        self.assertEqual((document.meeting, document.page_count, document.ocr_page_count), (meeting, 2, 0))
        self.add_chunks.assert_called_once()

    def test_existing_name_is_reused_ignoring_case(self):
        Meeting.objects.create(name="Design Review")
        self.client.post(self.url, {"meeting": "", "new_meeting": "design review", "files": [self.pdf()]})
        self.assertEqual(Meeting.objects.count(), 1)
        self.assertEqual(Document.objects.get().meeting.name, "Design Review")

    def test_same_file_twice_in_one_meeting_is_rejected(self):
        meeting = Meeting.objects.create(name="Weekly")
        self.client.post(self.url, {"meeting": meeting.pk, "files": [self.pdf()]})
        response = self.client.post(self.url, {"meeting": meeting.pk, "files": [self.pdf()]})
        self.assertContains(response, "is already in this meeting")
        self.assertEqual(Document.objects.count(), 1)

    def test_same_file_in_another_meeting_is_allowed(self):
        first, second = Meeting.objects.create(name="A"), Meeting.objects.create(name="B")
        self.client.post(self.url, {"meeting": first.pk, "files": [self.pdf()]})
        self.client.post(self.url, {"meeting": second.pk, "files": [self.pdf()]})
        self.assertEqual(Document.objects.count(), 2)

    def test_non_pdf_is_rejected_and_new_meeting_not_left_behind(self):
        fake = SimpleUploadedFile("notes.pdf", b"just text", content_type="application/pdf")
        response = self.client.post(self.url, {"meeting": "", "new_meeting": "Ghost", "files": [fake]})
        self.assertContains(response, "notes.pdf isn")
        self.assertEqual(Meeting.objects.count(), 0)

    def test_meeting_is_required(self):
        response = self.client.post(self.url, {"meeting": "", "new_meeting": " ", "files": [self.pdf()]})
        self.assertContains(response, "Choose a meeting or enter a name")

    def test_failed_indexing_leaves_nothing_behind(self):
        self.add_chunks.side_effect = RuntimeError("index down")
        response = self.client.post(self.url, {"meeting": "", "new_meeting": "Weekly", "files": [self.pdf()]})
        self.assertContains(response, "couldn")
        self.assertEqual((Document.objects.count(), Meeting.objects.count()), (0, 0))
        self.remove_document.assert_called_once()
        files = [name for _, _, names in os.walk(self.media) for name in names]
        self.assertEqual(files, [])

    def test_pdf_without_any_text_is_rejected_when_ocr_finds_nothing(self):
        blank = SimpleUploadedFile("blank.pdf", make_pdf(""), content_type="application/pdf")
        with mock.patch("minutes.pipeline.extract._ocr", return_value=""):
            response = self.client.post(self.url, {"meeting": "", "new_meeting": "Weekly", "files": [blank]})
        self.assertContains(response, "has no readable text")

    def test_scanned_page_goes_through_ocr(self):
        scan = SimpleUploadedFile("scan.pdf", make_pdf(""), content_type="application/pdf")
        with mock.patch("minutes.pipeline.extract._ocr", return_value=SENTENCE):
            self.client.post(self.url, {"meeting": "", "new_meeting": "Weekly", "files": [scan]})
        self.assertEqual(Document.objects.get().ocr_page_count, 1)


class SearchTests(StorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.meeting = Meeting.objects.create(name="Weekly review")
        self.document = Document.objects.create(
            meeting=self.meeting, title="MoM 12 Nov", file="x.pdf", sha256="a" * 64, page_count=4
        )
        self.url = reverse("minutes:search")

    def test_meeting_filter_is_passed_to_the_index(self):
        hit = Hit(self.document.pk, 3, "Welding of the manifold was deferred.", 0.5)
        with mock.patch("minutes.pipeline.index.search", return_value=[hit]) as search:
            response = self.client.get(self.url, {"q": "welding", "meeting": self.meeting.pk})
        search.assert_called_once_with(
            "welding", meeting_id=self.meeting.pk, limit=settings.SEARCH_RESULT_LIMIT
        )
        self.assertContains(response, "MoM 12 Nov")
        self.assertContains(response, "Page 3")
        self.assertContains(response, "<mark>Welding</mark>")

    def test_single_matching_pdf_shows_only_that_document_with_highlights(self):
        other = Document.objects.create(
            meeting=self.meeting, title="MoM 19 Nov", file="y.pdf", sha256="b" * 64, page_count=2
        )
        hit = Hit(self.document.pk, 3, "Welding of the manifold was deferred.", 0.5)
        layout = locate.Layout(612, 792, ["left:1%;top:2%;width:3%;height:4%"], [])
        with mock.patch("minutes.pipeline.index.search", return_value=[hit]), mock.patch(
            "minutes.pipeline.locate.locate_many", return_value={3: layout}
        ):
            response = self.client.get(self.url, {"q": "welding"})
        self.assertContains(response, "one document")
        self.assertContains(response, 'class="hl hl-passage"')
        self.assertContains(response, reverse("minutes:page_image", args=[self.document.pk, 3]))
        self.assertNotContains(response, other.title)

    def test_several_matching_pdfs_are_grouped_by_document(self):
        other = Document.objects.create(
            meeting=self.meeting, title="MoM 19 Nov", file="y.pdf", sha256="b" * 64, page_count=2
        )
        hits = [
            Hit(self.document.pk, 3, "Welding was deferred.", 0.5),
            Hit(other.pk, 1, "Welding resumed.", 0.4),
        ]
        with mock.patch("minutes.pipeline.index.search", return_value=hits):
            response = self.client.get(self.url, {"q": "welding"})
        self.assertContains(response, "2 documents")
        self.assertContains(response, reverse("minutes:page", args=[other.pk, 1]))

    def test_no_meeting_means_all_meetings(self):
        with mock.patch("minutes.pipeline.index.search", return_value=[]) as search:
            response = self.client.get(self.url, {"q": "welding"})
        self.assertIsNone(search.call_args.kwargs["meeting_id"])
        self.assertContains(response, "Nothing in any meeting is close")

    def test_empty_library_does_not_query_the_index(self):
        Document.objects.all().delete()
        Meeting.objects.all().delete()
        with mock.patch("minutes.pipeline.index.search") as search:
            response = self.client.get(self.url, {"q": "welding"})
        search.assert_not_called()
        self.assertContains(response, "No minutes have been uploaded yet")

    def test_index_failure_is_reported_not_raised(self):
        with mock.patch("minutes.pipeline.index.search", side_effect=RuntimeError("boom")):
            response = self.client.get(self.url, {"q": "welding"})
        self.assertContains(response, "Search isn")


class LibraryTests(StorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.meeting = Meeting.objects.create(name="Weekly review")
        self.document = Document.objects.create(
            meeting=self.meeting, title="MoM 12 Nov", file="x.pdf", sha256="a" * 64
        )

    def test_library_lists_documents_by_meeting(self):
        response = self.client.get(reverse("minutes:library"))
        self.assertContains(response, "Weekly review")
        self.assertContains(response, "MoM 12 Nov")

    def test_delete_clears_index_and_removes_empty_meeting(self):
        url = reverse("minutes:delete", args=[self.document.pk])
        self.assertContains(self.client.get(url), "Delete this document?")
        with mock.patch("minutes.pipeline.index.remove_document") as remove:
            self.client.post(url)
        remove.assert_called_once_with(self.document.pk)
        self.assertEqual((Document.objects.count(), Meeting.objects.count()), (0, 0))

    def test_index_failure_keeps_the_document(self):
        url = reverse("minutes:delete", args=[self.document.pk])
        with mock.patch("minutes.pipeline.index.remove_document", side_effect=RuntimeError):
            self.client.post(url)
        self.assertEqual(Document.objects.count(), 1)
