from django.db import models
from django.db.models.functions import Lower


class Meeting(models.Model):
    name = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="minutes_meeting_name_ci_unique"),
        ]

    def __str__(self):
        return self.name


class Document(models.Model):
    meeting = models.ForeignKey(Meeting, on_delete=models.PROTECT, related_name="documents")
    title = models.CharField(max_length=255)
    file = models.FileField(upload_to="%Y/%m/")
    sha256 = models.CharField(max_length=64, editable=False)
    page_count = models.PositiveIntegerField(default=0)
    ocr_page_count = models.PositiveIntegerField(default=0)
    chunk_count = models.PositiveIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["meeting", "sha256"], name="minutes_document_unique_per_meeting"
            ),
        ]

    def __str__(self):
        return self.title
