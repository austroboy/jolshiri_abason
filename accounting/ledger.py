"""Posting engine: the only place that writes journal entries."""
from collections import defaultdict
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.utils import timezone

from .models import ZERO, Account, FiscalPeriod, JournalEntry, JournalLine

CHART = [
    # key, code, name, type, description
    ("bank_main", "1010", "Bank: operating account", "asset", "Main bank account of the platform"),
    ("gateway_clearing", "1100", "Receivable from SSLCommerz", "asset", "Paid by members but not yet settled to the bank"),
    ("advance_tax", "1300", "Advance income tax", "asset", "Tax deducted at source on bank interest"),
    ("guest_funds", "2010", "Guest money held for stays", "liability", "Stay payments and deposits not yet earned"),
    ("host_payable", "2020", "Payable to hosts", "liability", "Host share released but not yet paid out"),
    ("unearned_membership", "2030", "Membership fees not yet earned", "liability", "Registration fees for days still to come"),
    ("vat_payable", "2040", "VAT payable", "liability", "VAT collected inside fees, to deposit with NBR"),
    ("capital", "3010", "Authority fund", "equity", "Money put in by the Authority"),
    ("retained", "3020", "Retained surplus", "equity", "Net income of closed years"),
    ("membership_income", "4010", "Registration and renewal income", "income", ""),
    ("service_fee_income", "4020", "Service request fee income", "income", ""),
    ("stay_commission", "4030", "Stay commission income", "income", ""),
    ("featured_income", "4040", "Featured listing income", "income", ""),
    ("penalty_income", "4050", "Penalty income", "income", "Host cancellation penalties"),
    ("interest_income", "4060", "Bank interest income", "income", ""),
    ("other_income", "4090", "Other income", "income", ""),
    ("fee_refunds", "4900", "Fee refunds", "income", "Fees paid back; reduces income"),
    ("gateway_charges", "5010", "SSLCommerz charges", "expense", "Gateway charge on each payment"),
    ("bank_charges", "5020", "Bank charges and fees", "expense", "Maintenance fee, SMS and card charges"),
    ("excise_duty", "5030", "Excise duty", "expense", "Government duty on bank balances"),
    ("salaries", "5040", "Salaries and allowances", "expense", ""),
    ("office", "5050", "Office and utilities", "expense", ""),
    ("it_hosting", "5060", "Hosting, SMS and software", "expense", ""),
    ("other_expense", "5090", "Other expenses", "expense", ""),
]
Q2 = Decimal("0.01")


class LedgerError(Exception):
    pass


def ensure_chart():
    for key, code, name, typ, desc in CHART:
        if not Account.objects.filter(system_key=key).exists():
            acc = Account.objects.filter(code=code, system_key__isnull=True).first()
            if acc:
                acc.system_key = key
                acc.save(update_fields=["system_key"])
            else:
                Account.objects.create(system_key=key, code=code, name=name, type=typ, description=desc)


def acct(key):
    if isinstance(key, Account):
        return key
    try:
        return Account.objects.get(system_key=key)
    except Account.DoesNotExist:
        ensure_chart()
        return Account.objects.get(system_key=key)


def default_bank_ledger():
    from .models import BankAccount
    b = BankAccount.objects.filter(is_default=True, is_active=True).first() or BankAccount.objects.filter(is_active=True).first()
    return b.ledger if b else acct("bank_main")


def first_open_date(d):
    """The earliest date on or after d that is in an open month."""
    closed = set(FiscalPeriod.objects.filter(closed=True).values_list("year", "month"))
    while (d.year, d.month) in closed:
        d = (d.replace(day=1) + timedelta(days=32)).replace(day=1)
    return d


def post(*, date, memo, lines, source, source_key=None, reference="", user=None, allow_closed=False, reversal_of=None):
    """Write one balanced entry. lines: (account or key, debit, credit[, party[, memo]]).

    If the same source_key was posted before, the earlier entry is returned unchanged.
    """
    if source_key:
        found = JournalEntry.objects.filter(source_key=source_key).first()
        if found:
            return found
    clean = []
    for row in lines:
        account, dr, cr = row[0], Decimal(row[1] or 0).quantize(Q2, ROUND_HALF_UP), Decimal(row[2] or 0).quantize(Q2, ROUND_HALF_UP)
        party = row[3] if len(row) > 3 else None
        lmemo = row[4] if len(row) > 4 else ""
        # A negative amount moves to the other side.
        if dr < 0:
            dr, cr = ZERO, cr - dr
        if cr < 0:
            dr, cr = dr - cr, ZERO
        net = dr - cr
        if net == 0:
            continue
        clean.append((acct(account), net if net > 0 else ZERO, -net if net < 0 else ZERO, party, lmemo))
    total_dr = sum(r[1] for r in clean)
    total_cr = sum(r[2] for r in clean)
    if total_dr != total_cr:
        raise LedgerError(f"Entry does not balance: debit {total_dr}, credit {total_cr}.")
    if total_dr == 0:
        return None
    if FiscalPeriod.is_closed(date) and not allow_closed:
        if source == JournalEntry.Source.MANUAL or source == JournalEntry.Source.EXPENSE:
            raise LedgerError(f"{date:%B %Y} is closed. Use a date in an open month.")
        memo = f"{memo} (late posting for {date:%d %b %Y})"
        date = first_open_date(date)
    try:
        with transaction.atomic():
            e = JournalEntry.objects.create(date=date, memo=memo[:255], source=source, source_key=source_key,
                                            reference=reference[:80], created_by=user, reversal_of=reversal_of)
            e.number = f"JE{date:%y}-{e.pk:06d}"
            e.save(update_fields=["number"])
            JournalLine.objects.bulk_create([JournalLine(entry=e, account=a, debit=d, credit=c, party=p, memo=m[:200])
                                             for a, d, c, p, m in clean])
    except IntegrityError:
        if source_key:
            return JournalEntry.objects.get(source_key=source_key)
        raise
    return e


def reverse_entry(entry, user, reason, on_date=None):
    if hasattr(entry, "reversed_by"):
        raise LedgerError("This entry has already been reversed.")
    if entry.source == JournalEntry.Source.CLOSING:
        raise LedgerError("Year-end closing entries cannot be reversed here.")
    d = first_open_date(on_date or timezone.localdate())
    lines = [(l.account, l.credit, l.debit, l.party, l.memo) for l in entry.lines.all()]
    return post(date=d, memo=f"Reversal of {entry.number}: {reason}", lines=lines, source=JournalEntry.Source.REVERSAL,
                user=user, reversal_of=entry, source_key=f"rev:{entry.pk}")


# ------------------------------------------------------------------ balances

def lines_qs(start=None, end=None, exclude_closing=False):
    qs = JournalLine.objects.all()
    if start:
        qs = qs.filter(entry__date__gte=start)
    if end:
        qs = qs.filter(entry__date__lte=end)
    if exclude_closing:
        qs = qs.exclude(entry__source=JournalEntry.Source.CLOSING)
    return qs


def balance(account, start=None, end=None, exclude_closing=False):
    """Debit minus credit."""
    agg = lines_qs(start, end, exclude_closing).filter(account=acct(account)).aggregate(d=Sum("debit"), c=Sum("credit"))
    return ((agg["d"] or ZERO) - (agg["c"] or ZERO)).quantize(Q2, ROUND_HALF_UP)


def natural(account, start=None, end=None, exclude_closing=False):
    """Balance with the sign a reader expects: liabilities and income shown as positive."""
    a = acct(account)
    b = balance(a, start, end, exclude_closing)
    return b if a.debit_normal else -b


def balances_by_account(start=None, end=None, exclude_closing=False):
    rows = lines_qs(start, end, exclude_closing).values("account").annotate(d=Sum("debit"), c=Sum("credit"))
    return {r["account"]: (Decimal(r["d"] or 0).quantize(Q2, ROUND_HALF_UP), Decimal(r["c"] or 0).quantize(Q2, ROUND_HALF_UP)) for r in rows}


def daily_balances(account, start, end):
    """Closing balance (debit minus credit) for every day from start to end."""
    a = acct(account)
    opening = balance(a, end=start - timedelta(days=1))
    moves = defaultdict(lambda: ZERO)
    for r in lines_qs(start, end).filter(account=a).values("entry__date").annotate(d=Sum("debit"), c=Sum("credit")):
        moves[r["entry__date"]] += Decimal((r["d"] or ZERO) - (r["c"] or ZERO)).quantize(Q2, ROUND_HALF_UP)
    out, bal, d = [], opening, start
    while d <= end:
        bal += moves.get(d, ZERO)
        out.append((d, bal))
        d += timedelta(days=1)
    return out


def posted_for(prefix, account, party=None):
    """Credit minus debit posted on an account by entries whose key starts with prefix."""
    qs = JournalLine.objects.filter(entry__source_key__startswith=prefix, account=acct(account))
    if party is not None:
        qs = qs.filter(Q(party=party))
    agg = qs.aggregate(d=Sum("debit"), c=Sum("credit"))
    return Decimal((agg["c"] or ZERO) - (agg["d"] or ZERO)).quantize(Q2, ROUND_HALF_UP)
