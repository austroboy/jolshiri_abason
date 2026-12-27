from django import forms
from django.utils.translation import gettext_lazy as _

from core.validators import image_size

from .models import BlockedDate, BookingGuest, PayoutAccount, SeasonalPrice, StayListing, StayReview


def style(form):
    for f in form.fields.values():
        w = f.widget
        if isinstance(w, forms.CheckboxInput):
            w.attrs.setdefault("class", "check")
        elif not isinstance(w, (forms.CheckboxSelectMultiple, forms.RadioSelect)):
            w.attrs.setdefault("class", "input")


class StayListingForm(forms.ModelForm):
    SECTIONS = [
        (_("The place"), ["property", "title", "description", "space", "units", "max_guests", "bedrooms", "beds",
                          "bathrooms"]),
        (_("Facilities"), ["amenities"]),
        (_("Rules and arrival"), ["checkin_time", "checkout_time", "house_rules", "nearby", "semi_notice"]),
        (_("Price"), ["base_price", "weekend_price", "weekly_discount", "monthly_discount", "cleaning_fee",
                      "extra_guest_fee", "extra_guest_after", "security_deposit"]),
        (_("Availability and booking"), ["min_nights", "max_nights", "advance_notice_days", "prep_days", "instant_book",
                                         "approval_hours", "cancellation_policy"]),
    ]

    class Meta:
        model = StayListing
        fields = ["property", "title", "description", "space", "units", "max_guests", "bedrooms", "beds", "bathrooms",
                  "amenities", "house_rules", "nearby", "semi_notice", "checkin_time", "checkout_time", "base_price",
                  "weekend_price", "weekly_discount", "monthly_discount", "cleaning_fee", "extra_guest_fee",
                  "extra_guest_after", "security_deposit", "min_nights", "max_nights", "advance_notice_days",
                  "prep_days", "instant_book", "approval_hours", "cancellation_policy"]
        widgets = {"description": forms.Textarea(attrs={"rows": 5}), "house_rules": forms.Textarea(attrs={"rows": 3}),
                   "nearby": forms.Textarea(attrs={"rows": 2}), "semi_notice": forms.Textarea(attrs={"rows": 2}),
                   "amenities": forms.CheckboxSelectMultiple, "cancellation_policy": forms.RadioSelect,
                   "checkin_time": forms.TimeInput(attrs={"type": "time"}),
                   "checkout_time": forms.TimeInput(attrs={"type": "time"})}

    def __init__(self, *args, properties=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["property"].queryset = properties
        self.fields["property"].label = _("Building or flat")
        style(self)

    def sections(self):
        return [(t, [self[n] for n in names]) for t, names in self.SECTIONS]

    def clean(self):
        d = super().clean()
        prop = d.get("property")
        if prop and prop.completion == "semi" and not d.get("semi_notice"):
            self.add_error("semi_notice", _("Tell guests honestly about lift, gas, noise and construction hours."))
        if d.get("min_nights") and d.get("max_nights") and d["min_nights"] > d["max_nights"]:
            self.add_error("max_nights", _("Must be at least the minimum."))
        return d


class PhotoForm(forms.Form):
    photos = forms.ImageField(label=_("Add photos"), required=True)

    def clean_photos(self):
        f = self.cleaned_data["photos"]
        image_size(f)
        return f


class BlockForm(forms.ModelForm):
    class Meta:
        model = BlockedDate
        fields = ["start", "end", "reason"]
        widgets = {"start": forms.DateInput(attrs={"type": "date"}), "end": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)

    def clean(self):
        d = super().clean()
        if d.get("start") and d.get("end") and d["end"] <= d["start"]:
            self.add_error("end", _("Must be after the start."))
        return d


class SeasonForm(forms.ModelForm):
    class Meta:
        model = SeasonalPrice
        fields = ["name", "start", "end", "price"]
        widgets = {"start": forms.DateInput(attrs={"type": "date"}), "end": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)


class DatesForm(forms.Form):
    check_in = forms.DateField(label=_("Check-in"), widget=forms.DateInput(attrs={"type": "date"}))
    check_out = forms.DateField(label=_("Check-out"), widget=forms.DateInput(attrs={"type": "date"}))
    guests = forms.IntegerField(label=_("Guests"), min_value=1, max_value=30, initial=2)
    message = forms.CharField(label=_("Message to host (optional)"), required=False,
                              widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)


class GuestForm(forms.ModelForm):
    class Meta:
        model = BookingGuest
        fields = ["full_name", "id_type", "id_number", "nationality", "visa_number", "phone"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)

    def clean(self):
        d = super().clean()
        if d.get("nationality") and d["nationality"].strip().lower() not in ("bangladeshi", "bangladesh"):
            if d.get("id_type") != "passport":
                self.add_error("id_type", _("Foreign guests must give a passport."))
            if not d.get("visa_number"):
                self.add_error("visa_number", _("Required for foreign guests."))
        return d


class PayoutAccountForm(forms.ModelForm):
    class Meta:
        model = PayoutAccount
        fields = ["method", "account_name", "account_number", "bank_name", "branch", "routing_number"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)


class ReviewForm(forms.ModelForm):
    class Meta:
        model = StayReview
        fields = ["overall", "cleanliness", "accuracy", "location", "communication", "value", "text"]
        widgets = {"text": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, about_host=True, **kwargs):
        super().__init__(*args, **kwargs)
        stars = [(i, "★" * i) for i in range(5, 0, -1)]
        for n in ["overall", "cleanliness", "accuracy", "location", "communication", "value"]:
            if n in self.fields:
                self.fields[n] = forms.TypedChoiceField(choices=stars, coerce=int, label=self.fields[n].label, empty_value=None,
                                                        required=n == "overall")
        if not about_host:
            for n in ["cleanliness", "accuracy", "location", "value"]:
                del self.fields[n]
        style(self)


class ClaimForm(forms.Form):
    amount = forms.DecimalField(label=_("Amount to keep from the deposit (BDT)"), min_value=1)
    reason = forms.CharField(label=_("What was damaged"), widget=forms.Textarea(attrs={"rows": 3}))
    photo = forms.ImageField(label=_("Photo of the damage"))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)
