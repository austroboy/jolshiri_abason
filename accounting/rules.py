"""How each business event is written in the books (SRS ACC-03..ACC-15).

Every function is safe to call more than once: it posts only what is missing.
"""
import logging
import calendar
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from payments.models import Payment, Refund

from . import ledger
from .ledger import Q2, acct, post
from .models import (ZERO, BankDeduction, BankDeductionRule, FinanceSetting, GatewayChargeRate, JournalEntry,
                     JournalLine, RevenueSchedule)

log = logging.getLogger("accounting")
S = JournalEntry.Source
OFFLINE = ("Waiver", "Offline deposit")
PAID_STATES = (Payment.Status.PAID, Payment.Status.REFUNDED, Payment.Status.PART_REFUNDED)
INCOME_FOR = {
    Payment.Purpose.REGISTRATION: ("membership_income", "vat_on_membership"),
    Payment.Purpose.RENEWAL: ("membership_income", "vat_on_membership"),
    Payment.Purpose.SERVICE_FEE: ("service_fee_income", "vat_on_service_fee"),
    Payment.Purpose.FEATURED: ("featured_income", "vat_on_featured"),
    Payment.Purpose.OTHER: ("other_income", None),
}


def local_day(dt):
    return timezone.localdate(dt) if dt else timezone.localdate()


def split_vat(gross, flag, cfg=None):
    """Return (net, vat) for an amount that includes VAT."""
    cfg = cfg or FinanceSetting.load()
    gross = Decimal(gross)
    if not flag or not getattr(cfg, flag, False) or cfg.vat_pct <= 0:
        return gross, ZERO
    vat = (gross * cfg.vat_pct / (Decimal(100) + cfg.vat_pct)).quantize(Q2, ROUND_HALF_UP)
    return gross - vat, vat


# ------------------------------------------------------------------ SSLCommerz charges

def charge_rate(payment, on=None):
    on = on or local_day(payment.paid_at)
    text = f"{payment.method} {payment.card_brand}"
    rates = list(GatewayChargeRate.objects.filter(is_active=True, effective_from__lte=on).order_by("-effective_from"))
    for r in rates:
        if not r.is_default and r.matches(text):
            return r
    return next((r for r in rates if r.is_default), None)


def expected_charge(payment):
    if payment.method in OFFLINE:
        return None, ZERO
    r = charge_rate(payment)
    return r, (r.charge_for(payment.amount) if r else ZERO)


def actual_charge(payment):
    if payment.method in OFFLINE:
        return ZERO
    if payment.store_amount is None:
        return None
    return (payment.amount - payment.store_amount).quantize(Q2, ROUND_HALF_UP)


# ------------------------------------------------------------------ payments and refunds

def post_payment(p):
    if p.status not in PAID_STATES or p.amount <= 0:
        return None
    key = f"pay:{p.pk}"
    if JournalEntry.objects.filter(source_key=key).exists():
        return None
    cfg = FinanceSetting.load()
    day = local_day(p.paid_at)
    lines = []
    if p.method in OFFLINE:
        lines.append((ledger.default_bank_ledger(), p.amount, 0, None, p.method))
    else:
        charge = actual_charge(p)
        if charge is None:
            charge = expected_charge(p)[1]
        lines += [("gateway_clearing", p.amount - charge, 0, None, p.method),
                  ("gateway_charges", charge, 0, None, p.method or "Gateway charge")]
    if p.purpose == Payment.Purpose.BOOKING:
        lines.append(("guest_funds", 0, p.amount, p.profile, p.description))
    else:
        income, flag = INCOME_FOR.get(p.purpose, ("other_income", None))
        net, vat = split_vat(p.amount, flag, cfg)
        if income == "membership_income" and cfg.defer_membership:
            lines.append(("unearned_membership", 0, net, p.profile, p.description))
            RevenueSchedule.objects.get_or_create(payment=p, defaults={"total": net})
        else:
            lines.append((income, 0, net, p.profile, p.description))
        lines.append(("vat_payable", 0, vat, None, "VAT inside fee"))
    return post(date=day, memo=p.description or p.get_purpose_display(), lines=lines, source=S.PAYMENT,
                source_key=key, reference=p.tran_id)


def _vat_share(p):
    """Part of the payment that was booked as VAT."""
    agg = JournalLine.objects.filter(entry__source_key=f"pay:{p.pk}", account=acct("vat_payable"))
    vat = sum((l.credit - l.debit for l in agg), ZERO)
    return vat


def post_refund(r):
    if r.status != Refund.Status.COMPLETED:
        return None
    key = f"refund:{r.pk}"
    if JournalEntry.objects.filter(source_key=key).exists():
        return None
    p = r.payment
    post_payment(p)
    day = local_day(r.completed_at)
    lines = [(ledger.default_bank_ledger() if p.method in OFFLINE else "gateway_clearing", 0, r.amount, None, "Paid back")]
    if p.purpose == Payment.Purpose.BOOKING:
        lines.append(("guest_funds", r.amount, 0, p.profile, r.reason))
    else:
        vat_total = _vat_share(p)
        vat = (r.amount * vat_total / p.amount).quantize(Q2, ROUND_HALF_UP) if p.amount else ZERO
        net = r.amount - vat
        lines.append(("vat_payable", vat, 0, None, "VAT returned"))
        sched = RevenueSchedule.objects.select_for_update().filter(payment=p).first()
        from_unearned = ZERO
        if sched:
            from_unearned = max(ZERO, min(net, sched.remaining))
            sched.refunded += from_unearned
            sched.save(update_fields=["refunded"])
        lines.append(("unearned_membership", from_unearned, 0, p.profile, r.reason))
        lines.append(("fee_refunds", net - from_unearned, 0, p.profile, r.reason))
    return post(date=day, memo=f"Refund on {p.tran_id}: {r.reason}", lines=lines, source=S.REFUND, source_key=key,
                reference=r.reference)


# ------------------------------------------------------------------ stays

def sync_booking(b):
    """Move the host share and our commission out of guest money once released (ACC-09)."""
    p = b.payment
    if not p or p.status not in PAID_STATES:
        return None
    post_payment(p)
    released = b.released_at is not None
    target_host = b.host_share if released else ZERO
    target_comm = b.commission if released else ZERO
    prefix = f"stay:{b.pk}:"
    host = b.listing.host
    done_host = ledger.posted_for(prefix, "host_payable")
    done_comm = ledger.posted_for(prefix, "stay_commission") + ledger.posted_for(prefix, "vat_payable")
    d_host, d_comm = target_host - done_host, target_comm - done_comm
    if d_host == 0 and d_comm == 0:
        return None
    net, vat = split_vat(d_comm, "vat_on_commission")
    n = JournalEntry.objects.filter(source_key__startswith=prefix).count() + 1
    return post(date=local_day(b.released_at), memo=f"Stay {b.code}: host share and commission",
                lines=[("guest_funds", d_host + d_comm, 0, b.guest, b.code),
                       ("host_payable", 0, d_host, host, b.code),
                       ("stay_commission", 0, net, None, f"{b.commission_pct}% of stay"),
                       ("vat_payable", 0, vat, None, "VAT on commission")],
                source=S.STAY, source_key=f"{prefix}{n}", reference=b.code)


def post_payout(po):
    if po.status != "paid":
        return None
    return post(date=local_day(po.paid_at), memo=f"Payout to {po.host.display_name}",
                lines=[("host_payable", po.amount, 0, po.host, po.reference),
                       (ledger.default_bank_ledger(), 0, po.amount, None, po.reference)],
                source=S.PAYOUT, source_key=f"payout:{po.pk}", reference=po.reference)


def post_penalty(hp):
    return post(date=local_day(hp.created_at), memo=f"Cancellation penalty, stay {hp.booking.code}",
                lines=[("host_payable", hp.amount, 0, hp.host, hp.booking.code),
                       ("penalty_income", 0, hp.amount, hp.host, hp.booking.code)],
                source=S.PENALTY, source_key=f"penalty:{hp.pk}", reference=hp.booking.code)


# ------------------------------------------------------------------ membership income earned over time

def month_end(d):
    return (d.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)


def _schedule_dates(s):
    if s.start and s.end:
        return s.start, s.end
    m = getattr(s.payment, "membership", None)
    if m:
        s.start, s.end = local_day(m.starts_at), local_day(m.ends_at)
    else:
        s.start = local_day(s.payment.paid_at)
        s.end = s.start + timedelta(days=365)
    s.save(update_fields=["start", "end"])
    return s.start, s.end


def recognize_revenue(through=None):
    """Earn membership fees for every day up to `through` (default yesterday). One entry per month end crossed."""
    through = through or timezone.localdate() - timedelta(days=1)
    todo = RevenueSchedule.objects.select_related("payment").exclude(recognized_through__gte=through)
    stops = {}
    for s in todo:
        start, end = _schedule_dates(s)
        cursor = s.recognized_through or (start - timedelta(days=1))
        while cursor < through:
            stop = min(month_end(cursor + timedelta(days=1)), through)
            stops.setdefault(stop, []).append(s.pk)
            cursor = stop
    count = 0
    for stop in sorted(stops):
        lines = []
        with transaction.atomic():
            for s in RevenueSchedule.objects.select_for_update().filter(pk__in=stops[stop]).select_related("payment"):
                if s.recognized_through and s.recognized_through >= stop:
                    continue
                start, end = s.start, s.end
                days = max(1, (end - start).days)
                elapsed = min(days, max(0, (stop - start).days + 1))
                due = ((s.total - s.refunded) * elapsed / days).quantize(Q2, ROUND_HALF_UP)
                amount = min(due - s.recognized, s.remaining)
                if amount > 0:
                    lines.append(("unearned_membership", amount, 0, s.payment.profile, s.payment.tran_id))
                    lines.append(("membership_income", 0, amount, s.payment.profile, s.payment.tran_id))
                    s.recognized += amount
                s.recognized_through = stop
                s.save(update_fields=["recognized", "recognized_through"])
            if lines:
                post(date=stop, memo=f"Membership fees earned up to {stop:%d %b %Y}", lines=lines, source=S.RECOGNITION)
                count += 1
    return count


# ------------------------------------------------------------------ bank deductions and interest

def deduction_base(rule, due):
    step = rule.step_months
    m, y = due.month - step, due.year
    while m <= 0:
        m += 12
        y -= 1
    start = date(y, m, min(due.day, calendar.monthrange(y, m)[1])) + timedelta(days=1)
    if rule.base == BankDeductionRule.Base.ON_DATE:
        return ledger.balance(rule.bank.ledger, end=due)
    series = [b for _d, b in ledger.daily_balances(rule.bank.ledger, start, due)]
    if not series:
        return ZERO
    if rule.base == BankDeductionRule.Base.MAX:
        return max(series)
    return (sum(series) / len(series)).quantize(Q2, ROUND_HALF_UP)


def apply_deduction(rule, due):
    if BankDeduction.objects.filter(rule=rule, due_date=due).exists():
        return None
    base = deduction_base(rule, due)
    amount = rule.compute(base)
    bank = rule.bank.ledger
    if rule.kind == BankDeductionRule.Kind.CHARGE:
        extra = (amount * rule.vat_pct / Decimal(100)).quantize(Q2, ROUND_HALF_UP)
        expense = rule.expense_account or acct("bank_charges")
        lines = [(expense, amount + extra, 0, None, f"{rule.name}" + (f" incl. VAT {extra}" if extra else "")),
                 (bank, 0, amount + extra, None, rule.name)]
    else:
        extra = (amount * rule.tax_pct / Decimal(100)).quantize(Q2, ROUND_HALF_UP)
        lines = [(bank, amount - extra, 0, None, rule.name), ("advance_tax", extra, 0, None, "Tax deducted at source"),
                 ("interest_income", 0, amount, None, rule.name)]
    with transaction.atomic():
        entry = None
        if amount > 0:
            entry = post(date=due, memo=f"{rule.name}, {rule.bank} (balance used: {base:,.2f})", lines=lines,
                         source=S.BANK, source_key=f"bank:{rule.pk}:{due}")
        return BankDeduction.objects.create(rule=rule, due_date=due, base_amount=base, amount=amount, vat_or_tax=extra,
                                            entry=entry)


def apply_due_deductions(today=None):
    today = today or timezone.localdate()
    n = 0
    for rule in BankDeductionRule.objects.filter(is_active=True, bank__is_active=True).select_related("bank"):
        start = rule.starts_on or rule.bank.opened_on or (today - timedelta(days=366))
        for due in rule.due_dates(start, today):
            if apply_deduction(rule, due):
                n += 1
    return n


def confirm_deduction(d, actual_total, user):
    """Record what the bank really took. Any difference is posted as an adjustment."""
    actual_total = Decimal(actual_total).quantize(Q2, ROUND_HALF_UP)
    diff = actual_total - d.expected_total
    d.actual_total = actual_total
    if diff and not d.adjustment_entry:
        bank = d.rule.bank.ledger
        if d.rule.kind == "charge":
            exp = d.rule.expense_account or acct("bank_charges")
            lines = [(exp, diff, 0), (bank, 0, diff)]
        else:
            lines = [(bank, diff, 0), ("interest_income", 0, diff)]
        d.adjustment_entry = post(date=ledger.first_open_date(timezone.localdate()),
                                  memo=f"{d.rule.name} {d.due_date:%d %b %Y}: bank statement differs by {diff}",
                                  lines=lines, source=S.BANK, user=user, source_key=f"bankadj:{d.pk}")
    d.save()
    return d


# ------------------------------------------------------------------ catch-up

def backfill():
    """Post anything that was missed, for example data created before this module was installed."""
    from stays.models import Booking, HostPenalty, Payout
    n = 0
    posted = set(JournalEntry.objects.filter(source_key__startswith="pay:").values_list("source_key", flat=True))
    for p in Payment.objects.filter(status__in=PAID_STATES, amount__gt=0).order_by("paid_at"):
        if f"pay:{p.pk}" not in posted and post_payment(p):
            n += 1
    for r in Refund.objects.filter(status=Refund.Status.COMPLETED).select_related("payment"):
        if post_refund(r):
            n += 1
    for b in Booking.objects.filter(payment__isnull=False).select_related("listing__host", "payment"):
        if sync_booking(b):
            n += 1
    for hp in HostPenalty.objects.select_related("booking", "host"):
        post_penalty(hp)
    for po in Payout.objects.filter(status="paid"):
        post_payout(po)
    return n


def safe(fn, *args):
    """Run a posting rule without ever breaking the business action that triggered it."""
    try:
        with transaction.atomic():
            return fn(*args)
    except Exception:  # noqa: BLE001 - the hourly catch-up posts it later
        log.exception("Posting failed in %s; it will be retried by accounting_housekeeping", fn.__name__)
        return None
