from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.models import Sector

from .models import (MaintenanceContract, ProviderInfo, Quotation, ServiceCategory, ServiceOffering, ServiceRequest,
                     ServiceReview, Technician)


def style(form):
    for f in form.fields.values():
        w = f.widget
        if isinstance(w, forms.CheckboxInput):
            w.attrs.setdefault("class", "check")
        elif not isinstance(w, (forms.CheckboxSelectMultiple, forms.RadioSelect)):
            w.attrs.setdefault("class", "input")


class RequestForm(forms.ModelForm):
    class Meta:
        model = ServiceRequest
        fields = ["category", "property", "sector", "address", "title", "description", "preferred_date",
                  "preferred_slot", "emergency"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3}),
                   "preferred_date": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, owner=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = ServiceCategory.objects.filter(is_active=True)
        self.fields["sector"].queryset = Sector.objects.filter(is_active=True)
        self.fields["property"].queryset = owner.properties.exclude(status="sold") if owner else None
        self.fields["property"].required = False
        self.fields["emergency"].label = _("Emergency (higher fee, faster answer)")
        style(self)

    def clean_preferred_date(self):
        d = self.cleaned_data["preferred_date"]
        if d < timezone.localdate():
            raise forms.ValidationError(_("Choose today or a later date."))
        return d


class QuoteForm(forms.ModelForm):
    class Meta:
        model = Quotation
        fields = ["amount", "visit_charge", "arrival", "warranty_days", "details"]
        widgets = {"details": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)


class OfferingForm(forms.ModelForm):
    class Meta:
        model = ServiceOffering
        fields = ["category", "title", "price_from", "price_to", "unit", "description"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = ServiceCategory.objects.filter(is_active=True)
        style(self)


class TechnicianForm(forms.ModelForm):
    class Meta:
        model = Technician
        fields = ["name", "phone", "licence_no", "skills", "photo"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)


class ProviderInfoForm(forms.ModelForm):
    class Meta:
        model = ProviderInfo
        fields = ["sectors", "hours", "emergency", "years", "team_size", "shop_photo"]
        widgets = {"sectors": forms.CheckboxSelectMultiple}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sectors"].queryset = Sector.objects.filter(is_active=True)
        self.fields["sectors"].help_text = _("Leave empty to serve every sector")
        style(self)


class ReviewForm(forms.ModelForm):
    class Meta:
        model = ServiceReview
        fields = ["overall", "quality", "timeliness", "cost", "conduct", "text"]
        widgets = {"text": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        stars = [(i, "★" * i) for i in range(5, 0, -1)]
        for n in ["overall", "quality", "timeliness", "cost", "conduct"]:
            self.fields[n] = forms.TypedChoiceField(choices=stars, coerce=int, required=n == "overall", empty_value=None,
                                                    label={"overall": _("Overall"), "quality": _("Quality of work"),
                                                           "timeliness": _("On time"), "cost": _("Fair price"),
                                                           "conduct": _("Behaviour")}[n])
        style(self)


class ContractForm(forms.ModelForm):
    class Meta:
        model = MaintenanceContract
        fields = ["property", "category", "scope", "visits_per_year", "yearly_price", "start", "end"]
        widgets = {"scope": forms.Textarea(attrs={"rows": 3}), "start": forms.DateInput(attrs={"type": "date"}),
                   "end": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, owner=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["property"].queryset = owner.properties.exclude(status="sold")
        style(self)
