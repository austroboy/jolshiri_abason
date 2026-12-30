from datetime import timedelta

from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.models import Notice

from .models import FAQ, ContentReport, GatePass, Page, Ticket

MAX_MB = 10


class Styled:
    def style(self):
        for f in self.fields.values():
            w = f.widget
            if isinstance(w, forms.CheckboxInput):
                w.attrs.setdefault("class", "check")
            elif not isinstance(w, (forms.RadioSelect, forms.CheckboxSelectMultiple)):
                w.attrs.setdefault("class", "input")


def check_file(f):
    if f and f.size > MAX_MB * 1024 * 1024:
        raise forms.ValidationError(_("The file is larger than %(n)s MB.") % {"n": MAX_MB})
    if f and not f.name.lower().rsplit(".", 1)[-1] in ("jpg", "jpeg", "png", "pdf", "webp"):
        raise forms.ValidationError(_("Attach a photo or a PDF."))
    return f


class TicketForm(Styled, forms.Form):
    category = forms.ChoiceField(label=_("Topic"), choices=Ticket.Category.choices)
    related = forms.ChoiceField(label=_("What is it about"), required=False)
    subject = forms.CharField(label=_("Subject"), max_length=160)
    body = forms.CharField(label=_("Tell us what happened"), widget=forms.Textarea(attrs={"rows": 6}))
    amount = forms.DecimalField(label=_("Amount you are asking back (BDT)"), required=False, min_value=0,
                                max_digits=12, decimal_places=2)
    priority = forms.ChoiceField(label=_("How urgent"), choices=Ticket.Priority.choices, initial="normal")
    attachment = forms.FileField(label=_("Photo or PDF (optional)"), required=False)

    def __init__(self, *args, kind="support", items=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.kind = kind
        if kind == "dispute":
            self.fields["related"].required = True
            self.fields["related"].choices = [("", _("Choose…"))] + [(k, lbl) for k, lbl, *_r in items]
            self.fields["subject"].label = _("Short title of the dispute")
            self.fields["body"].label = _("Your side of the story")
            del self.fields["priority"]
        else:
            del self.fields["related"]
            del self.fields["amount"]
        self.style()

    def clean_attachment(self):
        return check_file(self.cleaned_data.get("attachment"))


class ReplyForm(Styled, forms.Form):
    body = forms.CharField(label=_("Your reply"), widget=forms.Textarea(attrs={"rows": 4}))
    attachment = forms.FileField(label=_("Photo or PDF (optional)"), required=False)
    internal = forms.BooleanField(label=_("Staff note only"), required=False)

    def __init__(self, *args, staff=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not staff:
            del self.fields["internal"]
        self.style()

    def clean_attachment(self):
        return check_file(self.cleaned_data.get("attachment"))


class ReportForm(Styled, forms.Form):
    reason = forms.ChoiceField(label=_("What is wrong"), choices=ContentReport.Reason.choices, widget=forms.RadioSelect)
    details = forms.CharField(label=_("More details (optional)"), required=False, widget=forms.Textarea(attrs={"rows": 3}),
                              max_length=1000)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style()


class GatePassForm(Styled, forms.ModelForm):
    date = forms.DateField(label=_("Date of visit"), widget=forms.DateInput(attrs={"type": "date"}))
    days = forms.IntegerField(label=_("For how many days"), min_value=1, max_value=30, initial=1)

    class Meta:
        model = GatePass
        fields = ["kind", "guest_name", "guest_mobile", "persons", "vehicle_no", "purpose", "destination", "multi_entry"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["kind"].choices = [c for c in GatePass.Kind.choices if c[0] in ("visitor", "worker", "delivery")]
        self.fields["date"].initial = timezone.localdate()
        self.order_fields(["kind", "guest_name", "guest_mobile", "persons", "vehicle_no", "date", "days", "destination",
                           "purpose", "multi_entry"])
        self.style()

    def clean_date(self):
        d = self.cleaned_data["date"]
        if d < timezone.localdate():
            raise forms.ValidationError(_("Choose today or a later date."))
        if d > timezone.localdate() + timedelta(days=60):
            raise forms.ValidationError(_("Passes can be made up to 60 days ahead."))
        return d


class PageForm(Styled, forms.ModelForm):
    class Meta:
        model = Page
        fields = ["title", "slug", "summary", "body", "title_bn", "summary_bn", "body_bn", "is_published", "in_footer", "order"]
        widgets = {"body": forms.Textarea(attrs={"rows": 18}), "body_bn": forms.Textarea(attrs={"rows": 18})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style()


class FAQForm(Styled, forms.ModelForm):
    class Meta:
        model = FAQ
        fields = ["question", "answer", "audience", "order", "is_published"]
        widgets = {"answer": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style()


class NoticeForm(Styled, forms.ModelForm):
    class Meta:
        model = Notice
        fields = ["title", "body", "title_bn", "body_bn", "kind", "audience", "is_published", "pinned"]
        widgets = {"body": forms.Textarea(attrs={"rows": 4}), "body_bn": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style()


class BroadcastForm(Styled, forms.Form):
    AUD = [("all", _("Everyone")), ("owner", _("Owners")), ("visitor", _("Visitors")), ("developer", _("Developers")),
           ("service", _("Service providers"))]
    audience = forms.ChoiceField(label=_("Send to"), choices=AUD)
    subject = forms.CharField(label=_("Subject"), max_length=150)
    body = forms.CharField(label=_("Message"), widget=forms.Textarea(attrs={"rows": 5}), max_length=2000)
    url = forms.CharField(label=_("Link (optional)"), required=False, max_length=200,
                          help_text=_("A page on this site, for example /stays/"))
    also_notice = forms.BooleanField(label=_("Also post on the home page notice board"), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style()

    def clean_url(self):
        u = self.cleaned_data["url"].strip()
        if u and not u.startswith("/"):
            raise forms.ValidationError(_("Use a link on this site, starting with /"))
        return u
