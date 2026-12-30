import re

from django import forms
from django.utils.translation import gettext_lazy as _

from core.models import Sector
from core.validators import image_size

from .models import WantedPost, OwnershipDocument, Property

PHONE = re.compile(r"(?:\+?88)?0?1[3-9][\s\-]?\d{2}[\s\-]?\d{3}[\s\-]?\d{3}")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
LINK = re.compile(r"(https?://|www\.)", re.I)

COMMON = ["title", "description", "sector", "road", "block", "plot_no", "for_sale", "for_developer", "asking_price",
          "negotiable", "for_rent", "rent_amount", "available_from", "video_url", "tour_url"]
LAND = ["size_katha", "dimensions", "facing", "is_corner", "road_width_ft", "permitted_floors", "soil_test"]
BUILDING = ["floors", "units_per_floor", "size_sqft", "completion", "year_built", "has_lift", "has_generator",
            "parking_spaces", "approved_plan", "occupancy"]
FLAT = ["floor_no", "size_sqft", "bedrooms", "bathrooms", "balconies", "facing", "completion", "has_lift",
        "has_generator", "parking_spaces", "gas", "service_charge", "furnished", "occupancy", "year_built"]
FIELDS_BY_KIND = {
    "plot": COMMON + LAND,
    "building": COMMON + ["size_katha", "dimensions", "facing", "is_corner", "road_width_ft"] + BUILDING,
    "flat": COMMON + FLAT,
}
SECTIONS = [
    (_("About the property"), ["title", "description"]),
    (_("Location"), ["sector", "road", "block", "plot_no"]),
    (_("Land"), ["size_katha", "dimensions", "facing", "is_corner", "road_width_ft", "permitted_floors", "soil_test"]),
    (_("Building"), ["floors", "units_per_floor", "floor_no", "size_sqft", "bedrooms", "bathrooms", "balconies",
                     "completion", "year_built", "has_lift", "has_generator", "parking_spaces", "approved_plan", "gas",
                     "service_charge", "furnished", "occupancy"]),
    (_("Offer"), ["for_sale", "for_developer", "asking_price", "negotiable", "for_rent", "rent_amount", "available_from"]),
    (_("Media links"), ["video_url", "tour_url"]),
]


class PropertyForm(forms.ModelForm):
    class Meta:
        model = Property
        fields = sorted(set(sum(FIELDS_BY_KIND.values(), [])))
        widgets = {"description": forms.Textarea(attrs={"rows": 5}),
                   "available_from": forms.DateInput(attrs={"type": "date"})}
        help_texts = {"plot_no": _("Never shown publicly. Used to check ownership."),
                      "road": _("Only the sector is shown publicly.")}

    def __init__(self, *args, kind=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.kind = kind or self.instance.kind
        keep = FIELDS_BY_KIND[self.kind]
        for name in list(self.fields):
            if name not in keep:
                del self.fields[name]
        self.fields["sector"].queryset = Sector.objects.filter(is_active=True)
        if self.kind == "plot":
            self.fields["size_katha"].required = True
        elif self.kind == "flat":
            self.fields["size_sqft"].required = True
            self.fields["size_sqft"].label = _("Flat size (sq ft)")
        else:
            self.fields["floors"].required = True
        for name, f in self.fields.items():
            css = "check" if isinstance(f.widget, forms.CheckboxInput) else "input"
            f.widget.attrs.setdefault("class", css)

    def sections(self):
        out = []
        for title, names in SECTIONS:
            fields = [self[n] for n in names if n in self.fields]
            if fields:
                out.append((title, fields))
        return out

    def clean(self):
        data = super().clean()
        # Contact details must not appear in public text (SRS MOD-03).
        for name in ("title", "description"):
            text = data.get(name) or ""
            if PHONE.search(text) or EMAIL.search(text) or LINK.search(text):
                self.add_error(name, _("Please remove phone numbers, email addresses and links. "
                                       "Buyers contact you through the platform's messages."))
        if not data.get("for_sale") and not data.get("for_developer") and not data.get("for_rent"):
            self.add_error("for_sale", _("Choose at least one: for sale, for rent, or offered to developers."))
        if data.get("for_rent") and not data.get("rent_amount"):
            self.add_error("rent_amount", _("Enter the monthly rent."))
        if data.get("for_sale") and not data.get("asking_price"):
            self.add_error("asking_price", _("Enter the asking price for a sale."))
        return data


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"class": "input", "accept": "image/*", "multiple": True}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, (list, tuple)):
            return [single(d, initial) for d in data]
        return [single(data, initial)]


class PhotoUploadForm(forms.Form):
    photos = MultipleFileField(label=_("Add photos"))

    def clean_photos(self):
        files = self.cleaned_data["photos"]
        for f in files:
            image_size(f)
            if not (getattr(f, "content_type", "") or "").startswith("image/"):
                raise forms.ValidationError(_("Only photos can be uploaded here."))
        return files


class OwnershipDocumentForm(forms.ModelForm):
    class Meta:
        model = OwnershipDocument
        fields = ["doc_type", "file"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in self.fields.values():
            f.widget.attrs["class"] = "input"


class SearchForm(forms.Form):
    SORTS = [("new", _("Newest")), ("price_low", _("Price: low to high")), ("price_high", _("Price: high to low")),
             ("size", _("Largest first"))]
    q = forms.CharField(required=False, label=_("Keywords"))
    kind = forms.ChoiceField(required=False, choices=[("", _("Any type"))] + list(Property.Kind.choices), label=_("Type"))
    sector = forms.ModelChoiceField(required=False, queryset=Sector.objects.filter(is_active=True),
                                    empty_label=_("Any sector"), label=_("Sector"))
    purpose = forms.ChoiceField(required=False, label=_("Offer"),
                                choices=[("", _("Any")), ("sale", _("For sale")), ("rent", _("For rent")),
                                         ("developer", _("For developers"))])
    road = forms.CharField(required=False, label=_("Road"), max_length=30)
    min_price = forms.DecimalField(required=False, label=_("Min price"), min_value=0)
    max_price = forms.DecimalField(required=False, label=_("Max price"), min_value=0)
    min_katha = forms.DecimalField(required=False, label=_("Min katha"), min_value=0)
    min_sqft = forms.IntegerField(required=False, label=_("Min sq ft"), min_value=0)
    bedrooms = forms.IntegerField(required=False, label=_("Bedrooms (min)"), min_value=0)
    min_floors = forms.IntegerField(required=False, label=_("Floors (min)"), min_value=0)
    completion = forms.ChoiceField(required=False, label=_("Completion"),
                                   choices=[("", _("Any"))] + [c for c in Property.Completion.choices if c[0] != "na"])
    facing = forms.ChoiceField(required=False, choices=[("", _("Any"))] + Property.FACING[1:], label=_("Facing"))
    corner = forms.BooleanField(required=False, label=_("Corner only"))
    lift = forms.BooleanField(required=False, label=_("With lift"))
    sort = forms.ChoiceField(required=False, choices=SORTS, label=_("Sort"))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in self.fields.values():
            f.widget.attrs["class"] = "check" if isinstance(f.widget, forms.CheckboxInput) else "input"


class WantedForm(forms.ModelForm):
    class Meta:
        model = WantedPost
        fields = ["purpose", "kind", "sector", "min_katha", "min_sqft", "bedrooms", "budget", "note"]
        widgets = {"note": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sector"].queryset = Sector.objects.filter(is_active=True)
        self.fields["sector"].empty_label = _("Any sector")
        for f in self.fields.values():
            f.widget.attrs["class"] = "input"

    def clean_note(self):
        text = self.cleaned_data.get("note") or ""
        if PHONE.search(text) or EMAIL.search(text) or LINK.search(text):
            raise forms.ValidationError(_("Please remove phone numbers, email addresses and links. "
                                          "Owners contact you through the platform's messages."))
        return text
