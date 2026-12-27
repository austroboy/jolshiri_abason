from django import forms
from django.utils.translation import gettext_lazy as _

from .models import VerificationDocument


class DocumentForm(forms.ModelForm):
    class Meta:
        model = VerificationDocument
        fields = ["doc_type", "file", "number", "expires_on"]
        widgets = {"expires_on": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, doc_types=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["doc_type"].queryset = doc_types
        self.fields["number"].required = False
        for f in self.fields.values():
            f.widget.attrs.setdefault("class", "input")


class DecisionForm(forms.Form):
    decision = forms.ChoiceField(choices=[("approve", _("Approve")), ("more", _("Ask for more documents")),
                                          ("reject", _("Reject and refund by rule"))], widget=forms.RadioSelect)
    message = forms.CharField(label=_("Message to applicant"), required=False,
                              widget=forms.Textarea(attrs={"rows": 3, "class": "input"}))
    internal_note = forms.CharField(label=_("Internal note"), required=False,
                                    widget=forms.Textarea(attrs={"rows": 2, "class": "input"}))

    def clean(self):
        d = super().clean()
        if d.get("decision") in ("more", "reject") and not d.get("message"):
            self.add_error("message", _("Tell the applicant what is needed or why."))
        return d
