from django import forms

from .models import Meeting


class MultipleFileInput(forms.FileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": "application/pdf,.pdf"}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        clean_one = super().clean
        if isinstance(data, (list, tuple)):
            return [clean_one(item, initial) for item in data]
        return [clean_one(data, initial)]


class UploadForm(forms.Form):
    meeting = forms.ModelChoiceField(
        Meeting.objects.all(), required=False, empty_label="New meeting…", label="Meeting"
    )
    new_meeting = forms.CharField(
        max_length=120,
        required=False,
        label="New meeting name",
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
    )
    files = MultipleFileField(label="PDF files")

    def clean_new_meeting(self):
        return " ".join(self.cleaned_data["new_meeting"].split())

    def clean(self):
        data = super().clean()
        if not data.get("meeting") and not data.get("new_meeting"):
            if "new_meeting" not in self.errors:
                self.add_error("new_meeting", "Choose a meeting or enter a name for a new one.")
        return data

    def resolve_meeting(self):
        """Return (meeting, created). A typed name that already exists reuses that meeting."""
        meeting = self.cleaned_data["meeting"]
        if meeting:
            return meeting, False
        name = self.cleaned_data["new_meeting"]
        existing = Meeting.objects.filter(name__iexact=name).first()
        if existing:
            return existing, False
        return Meeting.objects.create(name=name), True
