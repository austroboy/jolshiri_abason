from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.models import Profile

from .models import (Bid, DeveloperInfo, Milestone, OffPlatformPayment, PortfolioProject, ProgressPost, SiteVisit,
                     Tender, TenderQuestion, Variation)


def style(form):
    for f in form.fields.values():
        w = f.widget
        if isinstance(w, forms.CheckboxInput):
            w.attrs.setdefault("class", "check")
        elif not isinstance(w, (forms.RadioSelect, forms.CheckboxSelectMultiple)):
            w.attrs.setdefault("class", "input")


class TenderForm(forms.ModelForm):
    DEV = ["property", "title", "scope", "arrangement", "expected_amount", "expected_owner_share", "floors_wanted"]
    INT = ["property", "title", "scope", "rooms", "area_sqft", "style", "expected_amount", "budget_max", "start_by"]
    COMMON = ["closes_at", "seal_prices_from_owner", "invite_only", "invited"]

    class Meta:
        model = Tender
        fields = ["property", "title", "scope", "arrangement", "expected_amount", "expected_owner_share",
                  "floors_wanted", "rooms", "area_sqft", "style", "budget_max", "start_by", "closes_at",
                  "seal_prices_from_owner", "invite_only", "invited"]
        widgets = {"scope": forms.Textarea(attrs={"rows": 5}), "closes_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
                   "start_by": forms.DateInput(attrs={"type": "date"}),
                   "invited": forms.CheckboxSelectMultiple}

    def __init__(self, *args, kind=None, properties=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.kind = kind
        keep = (self.DEV if kind == Tender.Kind.DEVELOPMENT else self.INT) + self.COMMON
        for n in list(self.fields):
            if n not in keep:
                del self.fields[n]
        self.fields["property"].queryset = properties
        self.fields["property"].label = _("Plot") if kind == Tender.Kind.DEVELOPMENT else _("Building or flat")
        self.fields["invited"].queryset = Profile.objects.filter(kind="developer", status="active", is_verified=True)
        self.fields["invited"].required = False
        self.fields["invited"].label = _("Invite companies (for an invited-only tender)")
        self.fields["closes_at"].input_formats = ["%Y-%m-%dT%H:%M"]
        if not self.instance.pk:
            self.initial.setdefault("closes_at", (timezone.localtime() + timedelta(days=14)).replace(minute=0, second=0, microsecond=0))
        if kind == Tender.Kind.INTERIOR:
            self.fields["expected_amount"].label = _("Expected budget (BDT)")
        style(self)

    def clean_closes_at(self):
        v = self.cleaned_data["closes_at"]
        if v <= timezone.now() + timedelta(hours=24):
            raise forms.ValidationError(_("Give companies at least 24 hours to bid."))
        return v

    def clean(self):
        d = super().clean()
        if d.get("invite_only") and not d.get("invited"):
            self.add_error("invited", _("Choose at least one company to invite."))
        return d


class BidForm(forms.ModelForm):
    CONSTRUCTION = ["total_price", "rate_per_sqft", "duration_months", "floors_offered", "payment_stages",
                    "specification", "warranty_months"]
    JV = ["owner_share_pct", "signing_money", "flats_to_owner", "flat_size_sqft", "floors_offered", "handover_months",
          "delay_penalty_month", "interim_rent", "specification"]
    INTERIOR = ["total_price", "duration_months", "payment_stages", "specification", "warranty_months"]

    class Meta:
        model = Bid
        fields = ["arrangement", "total_price", "rate_per_sqft", "duration_months", "floors_offered", "payment_stages",
                  "specification", "warranty_months", "owner_share_pct", "signing_money", "flats_to_owner",
                  "flat_size_sqft", "handover_months", "delay_penalty_month", "interim_rent", "note", "attachment"]
        widgets = {"payment_stages": forms.Textarea(attrs={"rows": 3}), "specification": forms.Textarea(attrs={"rows": 4}),
                   "note": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, tender=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.tender = tender
        if tender.kind == Tender.Kind.INTERIOR:
            self.fields["arrangement"].choices = [("interior", _("Interior"))]
            self.fields["arrangement"].initial = "interior"
        else:
            opts = {"construction": [("construction", _("Construction contract"))], "jv": [("jv", _("Joint venture"))]}
            choices = opts.get(tender.arrangement, opts["construction"] + opts["jv"])
            self.fields["arrangement"].choices = choices
            self.fields["arrangement"].initial = choices[0][0]
        self.fields["arrangement"].widget = forms.RadioSelect(choices=self.fields["arrangement"].choices)
        style(self)

    def clean(self):
        d = super().clean()
        arr = d.get("arrangement")
        need = {"construction": ["total_price", "duration_months"], "jv": ["owner_share_pct", "handover_months"],
                "interior": ["total_price", "duration_months"]}.get(arr, [])
        for n in need:
            if d.get(n) in (None, ""):
                self.add_error(n, _("Required for this arrangement."))
        if arr == "jv" and d.get("owner_share_pct") is not None and not (0 < d["owner_share_pct"] < 100):
            self.add_error("owner_share_pct", _("Enter a share between 0 and 100."))
        # interior item lines come as parallel lists
        if arr == "interior" and self.data:
            rows = []
            keys = ["room", "item", "material", "qty", "rate"]
            cols = {k: self.data.getlist(f"item_{k}") for k in keys}
            for i in range(len(cols["item"])):
                row = {k: (cols[k][i].strip() if i < len(cols[k]) else "") for k in keys}
                if not row["item"]:
                    continue
                try:
                    Decimal(row["qty"] or "0")
                    Decimal(row["rate"] or "0")
                except InvalidOperation:
                    self.add_error(None, _("Quantity and rate must be numbers."))
                    break
                rows.append(row)
            self.instance.items = rows
        return d


class QuestionForm(forms.ModelForm):
    class Meta:
        model = TenderQuestion
        fields = ["question"]
        widgets = {"question": forms.Textarea(attrs={"rows": 2, "class": "input"})}


class DeveloperInfoForm(forms.ModelForm):
    class Meta:
        model = DeveloperInfo
        exclude = ["profile"]
        widgets = {"machinery": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)


class PortfolioForm(forms.ModelForm):
    class Meta:
        model = PortfolioProject
        exclude = ["developer"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)


class ProgressForm(forms.ModelForm):
    class Meta:
        model = ProgressPost
        fields = ["milestone", "text", "photo"]
        widgets = {"text": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["milestone"].queryset = project.milestones.all()
        self.fields["milestone"].required = False
        style(self)


class MilestoneForm(forms.ModelForm):
    class Meta:
        model = Milestone
        fields = ["title", "due_date", "payment_due"]
        widgets = {"due_date": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)


class VariationForm(forms.ModelForm):
    class Meta:
        model = Variation
        fields = ["description", "price_change", "days_change"]
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)


class OfflinePaymentForm(forms.ModelForm):
    class Meta:
        model = OffPlatformPayment
        fields = ["milestone", "amount", "paid_on", "reference"]
        widgets = {"paid_on": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["milestone"].queryset = project.milestones.all()
        self.fields["milestone"].required = False
        style(self)


class VisitForm(forms.ModelForm):
    class Meta:
        model = SiteVisit
        fields = ["when", "people", "note"]
        widgets = {"when": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["when"].input_formats = ["%Y-%m-%dT%H:%M"]
        style(self)

    def clean_when(self):
        v = self.cleaned_data["when"]
        if v < timezone.now() + timedelta(hours=2):
            raise forms.ValidationError(_("Choose a time at least two hours from now."))
        if not (8 <= timezone.localtime(v).hour < 19):
            raise forms.ValidationError(_("Visits are between 8 am and 7 pm."))
        return v
