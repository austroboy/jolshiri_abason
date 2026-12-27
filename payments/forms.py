from django import forms
from django.utils.translation import gettext_lazy as _

from .models import Coupon


class CheckoutForm(forms.Form):
    plan = forms.ModelChoiceField(queryset=None, widget=forms.RadioSelect, empty_label=None, label=_("Plan"))
    coupon_code = forms.CharField(label=_("Coupon or waiver code"), required=False, max_length=30,
                                  widget=forms.TextInput(attrs={"class": "input", "placeholder": _("Optional")}))
    agree = forms.BooleanField(label=_("I have read the refund policy shown above"))

    def __init__(self, *args, plans=None, kind=None, purpose=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["plan"].queryset = plans
        self.kind, self.purpose = kind, purpose
        self.fields["agree"].widget.attrs["class"] = "check"

    def clean_coupon_code(self):
        code = (self.cleaned_data.get("coupon_code") or "").strip().upper()
        if not code:
            return None
        coupon = Coupon.objects.filter(code__iexact=code).first()
        if not coupon or not coupon.is_usable(self.kind, self.purpose):
            raise forms.ValidationError(_("This code is not valid for this payment."))
        return coupon
