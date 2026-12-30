from django.db import models
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from core.models import Sector

# kind: (label, colour, icon)
KINDS = {
    "mosque": (_("Mosque"), "#0E7C4A", "mosque"),
    "bank": (_("Bank branch"), "#1C7ED6", "bank"),
    "atm": (_("ATM booth"), "#4C5FD5", "atm"),
    "hospital": (_("Hospital and clinic"), "#D6336C", "cross"),
    "pharmacy": (_("Pharmacy"), "#E8590C", "heart"),
    "school": (_("School and college"), "#7048E8", "cap"),
    "market": (_("Market and shops"), "#E8A202", "cart"),
    "police": (_("Police"), "#1F3A68", "police"),
    "fire": (_("Fire service"), "#C92A2A", "fire"),
    "park": (_("Park and lake walk"), "#66A80F", "tree"),
    "gate": (_("Main gate"), "#5F6B7A", "gate"),
    "community": (_("Community hall"), "#AE3EC9", "users"),
    "fuel": (_("Fuel and CNG"), "#8C5A3C", "fuel"),
    "bus": (_("Bus and shuttle stop"), "#1098AD", "bus"),
}


class Place(models.Model):
    """A useful place in or near Jolshiri, kept by the estate office (SRS: area information)."""

    kind = models.CharField(_("type"), max_length=12, choices=[(k, v[0]) for k, v in KINDS.items()], db_index=True)
    name = models.CharField(_("name"), max_length=120)
    name_bn = models.CharField(_("name in Bangla"), max_length=120, blank=True)
    sector = models.ForeignKey(Sector, null=True, blank=True, on_delete=models.SET_NULL, verbose_name=_("sector"))
    address = models.CharField(_("address"), max_length=200, blank=True)
    lat = models.DecimalField(_("latitude"), max_digits=9, decimal_places=6,
                              help_text=_("Right-click the place in Google Maps and copy the first number"))
    lng = models.DecimalField(_("longitude"), max_digits=9, decimal_places=6)
    phone = models.CharField(_("phone"), max_length=40, blank=True)
    hours = models.CharField(_("opening hours"), max_length=120, blank=True)
    open_24h = models.BooleanField(_("open 24 hours"), default=False)
    note = models.CharField(_("note"), max_length=200, blank=True, help_text=_("e.g. Jumma at 1:15 pm; women's section"))
    is_active = models.BooleanField(_("shown"), default=True)
    order = models.PositiveSmallIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["kind", "order", "name"]

    def __str__(self):
        return self.name

    @property
    def label(self):
        from django.utils.translation import get_language
        return self.name_bn if self.name_bn and (get_language() or "").startswith("bn") else self.name

    @property
    def meta(self):
        label, colour, icon = KINDS.get(self.kind, (self.kind, "#5F6B7A", "pin"))
        return {"code": self.kind, "label": label, "colour": colour, "icon": icon}

    @property
    def directions_url(self):
        return f"https://www.google.com/maps/dir/?api=1&destination={self.lat},{self.lng}"

    def get_absolute_url(self):
        return reverse("places:map") + f"?kind={self.kind}#p{self.pk}"
