import re

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

BD_MOBILE = re.compile(r"^(?:\+?88)?(01[3-9]\d{8})$")
INTL_MOBILE = re.compile(r"^\+[1-9]\d{7,14}$")


def normalize_mobile(value):
    """Return a mobile number in +8801XXXXXXXXX form, or +<country> for overseas."""
    raw = re.sub(r"[\s\-()]", "", value or "")
    m = BD_MOBILE.match(raw)
    if m:
        return "+88" + m.group(1)
    if INTL_MOBILE.match(raw):
        return raw
    raise ValidationError(
        _("Enter a Bangladeshi mobile number such as 01712345678, or an overseas number starting with +."),
        code="invalid_mobile",
    )


def validate_nid(value):
    digits = re.sub(r"\D", "", value or "")
    if len(digits) not in (10, 13, 17):
        raise ValidationError(_("NID number must have 10, 13 or 17 digits."), code="invalid_nid")
