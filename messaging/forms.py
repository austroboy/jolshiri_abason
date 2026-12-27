from django import forms

from .models import ChatPreference, Report


class PreferenceForm(forms.ModelForm):
    class Meta:
        model = ChatPreference
        fields = ["hide_last_seen", "away_enabled", "away_message", "quick_replies"]
        widgets = {"quick_replies": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in self.fields.values():
            f.widget.attrs["class"] = "check" if isinstance(f.widget, forms.CheckboxInput) else "input"


class ReportForm(forms.ModelForm):
    class Meta:
        model = Report
        fields = ["reason", "details"]
        widgets = {"details": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in self.fields.values():
            f.widget.attrs["class"] = "input"
