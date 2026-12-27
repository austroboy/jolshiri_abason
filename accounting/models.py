"""Double-entry books for the platform (SRS section 17, ACC-01..ACC-24)."""
import builtins
import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from accounts.models import Profile
from core.models import TimeStampedModel

MONEY = {"max_digits": 14, "decimal_places": 2}
PCT = {"max_digits": 6, "decimal_places": 3, "validators": [MinValueValidator(0), MaxValueValidator(100)]}
ZERO = Decimal("0.00")


class Account(models.Model):
    """One line of the chart of accounts."""

    class Type(models.TextChoices):
        ASSET = "asset", _("Asset")
        LIABILITY = "liability", _("Liability")
        EQUITY = "equity", _("Equity")
        INCOME = "income", _("Income")
        EXPENSE = "expense", _("Expense")

    code = models.CharField(_("code"), max_length=10, unique=True)
    name = models.CharField(_("name"), max_length=120)
    type = models.CharField(_("type"), max_length=10, choices=Type.choices)
    system_key = models.CharField(max_length=40, unique=True, null=True, blank=True, editable=False,
                                  help_text=_("Used by automatic posting. System accounts cannot be deleted."))
    description = models.CharField(_("description"), max_length=255, blank=True)
    is_active = models.BooleanField(_("in use"), default=True)

    class Meta:
        ordering = ["code"]
        verbose_name = _("ledger account")
        verbose_name_plural = _("chart of accounts")

    def __str__(self):
        return f"{self.code} · {self.name}"

    @builtins.property
    def debit_normal(self):
        return self.type in (self.Type.ASSET, self.Type.EXPENSE)


class FinanceSetting(TimeStampedModel):
    """Finance rules set by the Authority."""

    vat_pct = models.DecimalField(_("VAT rate (%)"), default=Decimal("15"), **PCT,
                                  help_text=_("Fees are treated as including VAT at this rate."))
    vat_on_membership = models.BooleanField(_("VAT on registration and renewal fees"), default=True)
    vat_on_service_fee = models.BooleanField(_("VAT on service request fees"), default=True)
    vat_on_commission = models.BooleanField(_("VAT on stay commission"), default=True)
    vat_on_featured = models.BooleanField(_("VAT on featured listing fees"), default=True)
    defer_membership = models.BooleanField(
        _("spread registration income over the validity period"), default=True,
        help_text=_("If on, a yearly fee is earned day by day. If off, it is income on the day it is paid."))
    fiscal_year_start_month = models.PositiveSmallIntegerField(
        _("fiscal year starts in month"), default=7, validators=[MinValueValidator(1), MaxValueValidator(12)],
        help_text=_("7 means July to June, as in Bangladesh."))
    charge_alert_bdt = models.DecimalField(_("flag charge differences above (BDT)"), default=Decimal("1.00"), **MONEY)
    auto_bank_deductions = models.BooleanField(_("post expected bank deductions automatically"), default=True)

    class Meta:
        verbose_name = verbose_name_plural = _("finance settings")

    def __str__(self):
        return "Finance settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]

    def fiscal_year_of(self, d):
        """Return the first day of the fiscal year that contains d."""
        m = self.fiscal_year_start_month
        y = d.year if d.month >= m else d.year - 1
        return date(y, m, 1)

    def fiscal_range(self, d):
        start = self.fiscal_year_of(d)
        end_y, end_m = (start.year + 1, start.month - 1) if start.month > 1 else (start.year, 12)
        return start, date(end_y, end_m, calendar.monthrange(end_y, end_m)[1])

    def fiscal_label(self, d):
        s, e = self.fiscal_range(d)
        return f"FY {s.year}-{str(e.year)[2:]}" if s.year != e.year else f"FY {s.year}"


class GatewayChargeRate(TimeStampedModel):
    """SSLCommerz charge for a group of payment methods, as in the merchant agreement (ACC-05)."""

    name = models.CharField(_("method group"), max_length=60, help_text=_("For example: Local cards, bKash"))
    keywords = models.CharField(_("matches payment methods containing"), max_length=200, blank=True,
                                help_text=_("Comma separated, matched against the card type SSLCommerz sends, "
                                            "for example: bkash  or  visa,master"))
    pct = models.DecimalField(_("charge (%)"), default=Decimal("0"), **PCT)
    fixed = models.DecimalField(_("fixed charge per payment (BDT)"), default=ZERO, **MONEY)
    effective_from = models.DateField(_("effective from"))
    is_default = models.BooleanField(_("use when nothing else matches"), default=False)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        ordering = ["name", "-effective_from"]
        verbose_name = _("SSLCommerz charge rate")
        verbose_name_plural = _("SSLCommerz charge rates")

    def __str__(self):
        return f"{self.name}: {self.pct}% + {self.fixed} from {self.effective_from:%d %b %Y}"

    def matches(self, text):
        text = (text or "").lower()
        return any(k.strip().lower() in text for k in self.keywords.split(",") if k.strip())

    def charge_for(self, amount):
        return (Decimal(amount) * self.pct / Decimal(100) + self.fixed).quantize(Decimal("0.01"), ROUND_HALF_UP)


class BankAccount(TimeStampedModel):
    name = models.CharField(_("name"), max_length=100, help_text=_("For example: Operating account"))
    bank_name = models.CharField(_("bank"), max_length=100)
    branch = models.CharField(_("branch"), max_length=100, blank=True)
    account_number = models.CharField(_("account number"), max_length=40)
    ledger = models.OneToOneField(Account, on_delete=models.PROTECT, related_name="bank_account", editable=False)
    opened_on = models.DateField(_("opened on"), null=True, blank=True)
    is_default = models.BooleanField(_("main account for payments and payouts"), default=False)
    is_active = models.BooleanField(_("in use"), default=True)

    class Meta:
        ordering = ["-is_default", "name"]
        verbose_name = _("bank account")

    def __str__(self):
        return f"{self.bank_name} · {self.name}"

    @builtins.property
    def masked(self):
        n = self.account_number
        return ("•" * max(0, len(n) - 4)) + n[-4:]

    def save(self, *args, **kwargs):
        if not self.ledger_id:
            used = set(Account.objects.filter(code__startswith="10").values_list("code", flat=True))
            code = next(f"10{i:02d}" for i in range(11, 100) if f"10{i:02d}" not in used)
            self.ledger = Account.objects.create(code=code, name=f"Bank: {self.bank_name} {self.name}",
                                                 type=Account.Type.ASSET)
        super().save(*args, **kwargs)
        if self.is_default:
            BankAccount.objects.exclude(pk=self.pk).filter(is_default=True).update(is_default=False)


class BankDeductionRule(TimeStampedModel):
    """A charge or interest the bank applies on a schedule: yearly, half-yearly, quarterly or monthly (ACC-08)."""

    class Kind(models.TextChoices):
        CHARGE = "charge", _("Charge taken by the bank")
        INTEREST = "interest", _("Interest paid by the bank")

    class Method(models.TextChoices):
        FIXED = "fixed", _("Fixed amount")
        PERCENT = "percent", _("Percent of balance")
        SLAB = "slab", _("Slab by balance")

    class Base(models.TextChoices):
        ON_DATE = "on_date", _("Balance on the deduction date")
        MAX = "max", _("Highest balance in the period")
        AVERAGE = "average", _("Average daily balance in the period")

    class Frequency(models.TextChoices):
        YEARLY = "yearly", _("Yearly")
        HALF = "half", _("Every 6 months")
        QUARTER = "quarter", _("Every 3 months")
        MONTHLY = "monthly", _("Monthly")

    bank = models.ForeignKey(BankAccount, on_delete=models.CASCADE, related_name="rules")
    name = models.CharField(_("name"), max_length=100, help_text=_("For example: Excise duty, Account maintenance fee"))
    kind = models.CharField(_("kind"), max_length=10, choices=Kind.choices, default=Kind.CHARGE)
    expense_account = models.ForeignKey(Account, null=True, blank=True, on_delete=models.PROTECT,
                                        limit_choices_to={"type": "expense"}, related_name="+",
                                        verbose_name=_("record charge as"))
    method = models.CharField(_("how it is worked out"), max_length=10, choices=Method.choices, default=Method.FIXED)
    amount = models.DecimalField(_("fixed amount (BDT)"), default=ZERO, **MONEY)
    pct = models.DecimalField(_("percent"), default=Decimal("0"), **PCT)
    slabs = models.TextField(_("slabs"), blank=True,
                             help_text=_("One line per slab: balance up to, then amount. Use * for the last line. "
                                         "Example:\n100000 0\n500000 150\n* 40000"))
    base = models.CharField(_("balance used"), max_length=10, choices=Base.choices, default=Base.ON_DATE)
    frequency = models.CharField(_("how often"), max_length=10, choices=Frequency.choices, default=Frequency.YEARLY)
    month = models.PositiveSmallIntegerField(_("month of first deduction"), default=12,
                                             validators=[MinValueValidator(1), MaxValueValidator(12)])
    day = models.PositiveSmallIntegerField(_("day of month"), default=31, help_text=_("31 means the last day."),
                                           validators=[MinValueValidator(1), MaxValueValidator(31)])
    vat_pct = models.DecimalField(_("VAT on the charge (%)"), default=Decimal("0"), **PCT)
    tax_pct = models.DecimalField(_("tax deducted from interest (%)"), default=Decimal("0"), **PCT)
    starts_on = models.DateField(_("start from"), null=True, blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    notes = models.CharField(_("notes"), max_length=255, blank=True)

    class Meta:
        ordering = ["bank", "kind", "name"]
        verbose_name = _("bank deduction rule")

    def __str__(self):
        return f"{self.name} ({self.get_frequency_display()})"

    @builtins.property
    def step_months(self):
        return {"yearly": 12, "half": 6, "quarter": 3, "monthly": 1}[self.frequency]

    def due_dates(self, start, end):
        """Every date between start and end (inclusive) when this rule applies."""
        out = []
        step = self.step_months
        months = sorted({((self.month - 1 + i * step) % 12) + 1 for i in range(12 // step)})
        for y in range(start.year, end.year + 1):
            for m in months:
                d = date(y, m, min(self.day, calendar.monthrange(y, m)[1]))
                if start <= d <= end:
                    out.append(d)
        return out

    def parsed_slabs(self):
        rows = []
        for line in self.slabs.splitlines():
            parts = line.replace(",", "").split()
            if len(parts) != 2:
                continue
            upto = None if parts[0] in ("*", "above") else Decimal(parts[0])
            rows.append((upto, Decimal(parts[1])))
        rows.sort(key=lambda r: (r[0] is None, r[0] or 0))
        return rows

    def compute(self, base_amount):
        base_amount = Decimal(base_amount)
        if self.method == self.Method.FIXED:
            value = self.amount
        elif self.method == self.Method.PERCENT:
            value = max(ZERO, base_amount) * self.pct / Decimal(100)
        else:
            value = ZERO
            for upto, amt in self.parsed_slabs():
                if upto is None or base_amount <= upto:
                    value = amt
                    break
        return Decimal(value).quantize(Decimal("0.01"), ROUND_HALF_UP)


class FiscalPeriod(models.Model):
    """A month of the books. A closed month takes no more entries (ACC-18)."""

    year = models.PositiveSmallIntegerField()
    month = models.PositiveSmallIntegerField()
    closed = models.BooleanField(default=False)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    closed_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-year", "-month"]
        constraints = [models.UniqueConstraint(fields=["year", "month"], name="one_period_per_month")]
        permissions = [("close_period", "Can close and reopen accounting periods")]

    def __str__(self):
        return date(self.year, self.month, 1).strftime("%B %Y")

    @builtins.property
    def start(self):
        return date(self.year, self.month, 1)

    @builtins.property
    def end(self):
        return date(self.year, self.month, calendar.monthrange(self.year, self.month)[1])

    @classmethod
    def is_closed(cls, d):
        return cls.objects.filter(year=d.year, month=d.month, closed=True).exists()


class JournalEntry(models.Model):
    """A balanced posting. Entries are never edited; mistakes are reversed (ACC-02)."""

    class Source(models.TextChoices):
        PAYMENT = "payment", _("Payment received")
        REFUND = "refund", _("Refund")
        STAY = "stay", _("Stay settlement")
        PAYOUT = "payout", _("Host payout")
        PENALTY = "penalty", _("Host penalty")
        SETTLEMENT = "settlement", _("SSLCommerz settlement")
        BANK = "bank", _("Bank deduction or interest")
        RECOGNITION = "recognition", _("Income earned over time")
        EXPENSE = "expense", _("Expense")
        VAT = "vat", _("VAT deposit")
        MANUAL = "manual", _("Manual journal")
        OPENING = "opening", _("Opening balance")
        CLOSING = "closing", _("Year-end closing")
        REVERSAL = "reversal", _("Reversal")

    number = models.CharField(max_length=20, unique=True, null=True, editable=False)
    date = models.DateField(db_index=True)
    memo = models.CharField(max_length=255)
    source = models.CharField(max_length=12, choices=Source.choices, db_index=True)
    source_key = models.CharField(max_length=60, unique=True, null=True, blank=True,
                                  help_text=_("Stops the same event being posted twice."))
    reference = models.CharField(max_length=80, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    reversal_of = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversed_by")

    class Meta:
        ordering = ["-date", "-id"]
        verbose_name = _("journal entry")
        verbose_name_plural = _("journal entries")
        permissions = [("view_finance", "Can see finance desk and reports"),
                       ("post_journal", "Can record expenses and journal entries")]

    def __str__(self):
        return f"{self.number} · {self.memo}"

    @builtins.property
    def total(self):
        return sum((l.debit for l in self.lines.all()), ZERO)


class JournalLine(models.Model):
    entry = models.ForeignKey(JournalEntry, on_delete=models.CASCADE, related_name="lines")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="lines")
    debit = models.DecimalField(default=ZERO, **MONEY)
    credit = models.DecimalField(default=ZERO, **MONEY)
    party = models.ForeignKey(Profile, null=True, blank=True, on_delete=models.PROTECT, related_name="ledger_lines")
    memo = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(condition=Q(debit__gte=0) & Q(credit__gte=0), name="line_not_negative"),
            models.CheckConstraint(condition=Q(debit=0) | Q(credit=0), name="line_one_side"),
        ]

    def __str__(self):
        return f"{self.account.code} Dr {self.debit} Cr {self.credit}"


class RevenueSchedule(models.Model):
    """A registration or renewal fee earned evenly over its validity (ACC-11)."""

    payment = models.OneToOneField("payments.Payment", on_delete=models.PROTECT, related_name="revenue_schedule")
    total = models.DecimalField(**MONEY)
    refunded = models.DecimalField(default=ZERO, **MONEY)
    recognized = models.DecimalField(default=ZERO, **MONEY)
    start = models.DateField(null=True, blank=True)
    end = models.DateField(null=True, blank=True)
    recognized_through = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]

    @builtins.property
    def remaining(self):
        return self.total - self.refunded - self.recognized


class GatewaySettlement(TimeStampedModel):
    """Money SSLCommerz paid into our bank (ACC-06)."""

    bank = models.ForeignKey(BankAccount, on_delete=models.PROTECT)
    date = models.DateField(_("date received"))
    amount = models.DecimalField(_("amount received"), **MONEY)
    reference = models.CharField(_("settlement reference"), max_length=80)
    note = models.CharField(_("note"), max_length=200, blank=True)
    entry = models.OneToOneField(JournalEntry, null=True, on_delete=models.PROTECT, editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-date"]


class BankDeduction(models.Model):
    """One application of a bank rule. Posted when due; confirmed against the statement."""

    rule = models.ForeignKey(BankDeductionRule, on_delete=models.PROTECT, related_name="deductions")
    due_date = models.DateField()
    base_amount = models.DecimalField(**MONEY)
    amount = models.DecimalField(**MONEY, help_text="Charge or gross interest")
    vat_or_tax = models.DecimalField(default=ZERO, **MONEY)
    entry = models.OneToOneField(JournalEntry, null=True, on_delete=models.PROTECT, related_name="+")
    actual_total = models.DecimalField(null=True, blank=True, **MONEY)
    adjustment_entry = models.OneToOneField(JournalEntry, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-due_date"]
        constraints = [models.UniqueConstraint(fields=["rule", "due_date"], name="one_deduction_per_due_date")]

    @builtins.property
    def expected_total(self):
        return self.amount + self.vat_or_tax if self.rule.kind == "charge" else self.amount - self.vat_or_tax


class StatementLine(models.Model):
    """A line from the bank statement, for reconciliation (ACC-16)."""

    bank = models.ForeignKey(BankAccount, on_delete=models.CASCADE, related_name="statement_lines")
    date = models.DateField()
    description = models.CharField(max_length=200)
    reference = models.CharField(max_length=80, blank=True)
    amount = models.DecimalField(help_text="Money in is positive, money out is negative", **MONEY)
    balance = models.DecimalField(null=True, blank=True, **MONEY)
    matched_line = models.OneToOneField(JournalLine, null=True, blank=True, on_delete=models.SET_NULL,
                                        related_name="statement_line")
    ignored = models.BooleanField(default=False)
    imported_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "id"]
