from django.db import models
from django.utils.translation import gettext_lazy as _


class TimeStampedModel(models.Model):
    """Base for every record: when it was created and last changed."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class SiteSetting(TimeStampedModel):
    """Single row of platform-wide settings, edited from the admin dashboard."""

    site_name = models.CharField(_("site name"), max_length=120, default="Jolshiri Abashon")
    tagline = models.CharField(
        _("tagline"), max_length=200,
        default="Property, developers, stays and services for Jolshiri Abashon",
    )
    support_phone = models.CharField(_("support phone"), max_length=30, blank=True, default="")
    support_email = models.EmailField(_("support email"), blank=True, default="")
    office_hours = models.CharField(_("help desk hours"), max_length=120, blank=True,
                                    default="Saturday to Thursday, 9 am to 5 pm",
                                    help_text=_("Shown on the home page. Leave empty to hide."))
    office_address = models.CharField(_("office address"), max_length=255, blank=True, default="")
    maintenance_mode = models.BooleanField(_("maintenance mode"), default=False)

    class Meta:
        verbose_name = _("site setting")
        verbose_name_plural = _("site settings")

    def __str__(self):
        return self.site_name

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj


class Notice(TimeStampedModel):
    """Official notice from the Authority, shown apart from user posts."""

    AUDIENCE_CHOICES = [
        ("all", _("Everyone")),
        ("owner", _("Owners")),
        ("visitor", _("Visitors")),
        ("developer", _("Developers")),
        ("service", _("Service providers")),
    ]
    KINDS = [("general", _("Announcement")), ("maintenance", _("Maintenance")), ("health", _("Health")),
             ("transport", _("Transport")), ("security", _("Security")), ("meeting", _("Meeting or event"))]
    KIND_META = {"general": ("#1F6F5C", "megaphone"), "maintenance": ("#E8590C", "wrench"), "health": ("#D6336C", "heart"),
                 "transport": ("#1098AD", "bus"), "security": ("#1F3A68", "shield"), "meeting": ("#7048E8", "users")}
    title = models.CharField(_("title"), max_length=200)
    body = models.TextField(_("body"), blank=True)
    title_bn = models.CharField(_("title in Bangla"), max_length=200, blank=True)
    body_bn = models.TextField(_("body in Bangla"), blank=True)
    kind = models.CharField(_("type"), max_length=12, choices=KINDS, default="general")
    audience = models.CharField(_("audience"), max_length=20, choices=AUDIENCE_CHOICES, default="all")
    is_published = models.BooleanField(_("published"), default=True)
    pinned = models.BooleanField(_("pinned"), default=False)

    class Meta:
        ordering = ["-pinned", "-created_at"]
        verbose_name = _("notice")
        verbose_name_plural = _("notices")

    def __str__(self):
        return self.title

    @staticmethod
    def _bn():
        from django.utils.translation import get_language
        return (get_language() or "").startswith("bn")

    @property
    def l_title(self):
        return self.title_bn if self._bn() and self.title_bn else self.title

    @property
    def l_body(self):
        return self.body_bn if self._bn() and self.body_bn else self.body

    @property
    def colour(self):
        return self.KIND_META.get(self.kind, self.KIND_META["general"])[0]

    @property
    def icon(self):
        return self.KIND_META.get(self.kind, self.KIND_META["general"])[1]

    @property
    def is_new(self):
        from django.utils import timezone
        return (timezone.now() - self.created_at).days < 3


class Sector(TimeStampedModel):
    """Master data supplied by the Authority (SRS D3, VER-04)."""

    name = models.CharField(_("name"), max_length=60, unique=True)
    order = models.PositiveSmallIntegerField(default=0)
    civilian_purchase_allowed = models.BooleanField(_("civilian purchase allowed"), default=False)
    sale_rule = models.CharField(_("who may buy"), max_length=255, blank=True,
                                 help_text=_("Shown on every listing in this sector."))
    stays_enabled = models.BooleanField(_("short stays allowed"), default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = _("sector")
        verbose_name_plural = _("sectors")

    def __str__(self):
        return self.name


class Plot(models.Model):
    """Known plots of the project, used to match ownership claims."""

    sector = models.ForeignKey(Sector, on_delete=models.PROTECT, related_name="plots")
    road = models.CharField(_("road"), max_length=30)
    plot_no = models.CharField(_("plot number"), max_length=30)
    size_katha = models.DecimalField(_("size (katha)"), max_digits=6, decimal_places=2, null=True, blank=True)
    allottee_name = models.CharField(_("allottee on record"), max_length=150, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["sector", "road", "plot_no"], name="unique_plot")]
        ordering = ["sector", "road", "plot_no"]

    def __str__(self):
        return f"{self.sector}, Road {self.road}, Plot {self.plot_no}"
