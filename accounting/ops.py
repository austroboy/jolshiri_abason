"""Finance desk actions: expenses, settlements, VAT, reconciliation and period close."""
import csv
import io
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from . import ledger
from .ledger import LedgerError, acct, post
from .models import (ZERO, Account, FinanceSetting, FiscalPeriod, GatewaySettlement, JournalEntry, JournalLine,
                     StatementLine)
from .reports import add_months

S = JournalEntry.Source


def record_expense(d, user):
    return post(date=d["date"], memo=f'{d["memo"]} · {d["payee"]}', reference=d.get("reference", ""), user=user,
                source=S.EXPENSE, lines=[(d["account"], d["amount"], 0, None, d["payee"]),
                                         (d["bank"].ledger, 0, d["amount"], None, d["memo"])])


def record_settlement(d, user):
    with transaction.atomic():
        e = post(date=d["date"], memo=f'SSLCommerz settlement {d["reference"]}', reference=d["reference"], user=user,
                 source=S.SETTLEMENT, lines=[(d["bank"].ledger, d["amount"], 0), ("gateway_clearing", 0, d["amount"])])
        GatewaySettlement.objects.create(bank=d["bank"], date=d["date"], amount=d["amount"], reference=d["reference"],
                                         note=d.get("note", ""), entry=e, created_by=user)
    return e


def record_vat_deposit(d, user):
    return post(date=d["date"], memo=f'VAT deposited for {d["period"]}', reference=d["reference"], user=user,
                source=S.VAT, lines=[("vat_payable", d["amount"], 0), (d["bank"].ledger, 0, d["amount"])])


def record_journal(head, lines, user):
    rows = [(l["account"], l.get("debit") or 0, l.get("credit") or 0, None, l.get("memo") or "")
            for l in lines if l.get("account") and (l.get("debit") or l.get("credit"))]
    if len(rows) < 2:
        raise LedgerError("A journal needs at least two lines.")
    return post(date=head["date"], memo=head["memo"], reference=head.get("reference", ""), user=user,
                source=S.MANUAL, lines=rows)


# ------------------------------------------------------------------ bank reconciliation

def _parse_date(v):
    v = (v or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d-%b-%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Date not understood: {v!r}")


def _num(v):
    v = (v or "").replace(",", "").replace("BDT", "").replace("৳", "").strip()
    if not v:
        return ZERO
    if v.startswith("(") and v.endswith(")"):
        v = "-" + v[1:-1]
    try:
        return Decimal(v)
    except InvalidOperation:
        raise ValueError(f"Amount not understood: {v!r}")


def import_statement(bank, fileobj):
    raw = fileobj.read()
    text = raw.decode("utf-8-sig", errors="replace") if isinstance(raw, bytes) else raw
    reader = csv.DictReader(io.StringIO(text))
    fields = {f.strip().lower(): f for f in (reader.fieldnames or [])}

    def col(row, *names):
        for n in names:
            if n in fields:
                return row.get(fields[n], "")
        return ""

    if "date" not in fields:
        raise ValueError("The file needs a 'date' column.")
    created, skipped = 0, 0
    with transaction.atomic():
        for i, row in enumerate(reader, start=2):
            try:
                d = _parse_date(col(row, "date", "value date", "transaction date"))
                if "amount" in fields:
                    amt = _num(col(row, "amount"))
                else:
                    amt = _num(col(row, "credit", "deposit", "money in")) - _num(col(row, "debit", "withdrawal", "money out"))
            except ValueError as exc:
                raise ValueError(f"Line {i}: {exc}")
            if amt == 0:
                continue
            desc = col(row, "description", "particulars", "narration", "details")[:200] or "-"
            ref = col(row, "reference", "ref", "cheque", "cheque no")[:80]
            bal = col(row, "balance")
            if StatementLine.objects.filter(bank=bank, date=d, amount=amt, description=desc, reference=ref).exists():
                skipped += 1
                continue
            StatementLine.objects.create(bank=bank, date=d, amount=amt, description=desc, reference=ref,
                                         balance=_num(bal) if bal.strip() else None)
            created += 1
    return created, skipped


def statement_start(bank):
    first = StatementLine.objects.filter(bank=bank).order_by("date").first()
    return first.date if first else None


def unmatched_book_lines(bank):
    """Book lines not yet seen on a statement. Lines before the first imported statement count as cleared."""
    qs = JournalLine.objects.filter(account=bank.ledger, statement_line__isnull=True)
    start = statement_start(bank)
    if start:
        qs = qs.filter(entry__date__gte=start)
    return qs.select_related("entry").order_by("entry__date", "id")


def auto_match(bank, days=5):
    """Match each statement line to one book line with the same amount and a close date."""
    n = 0
    book = list(unmatched_book_lines(bank))
    for s in StatementLine.objects.filter(bank=bank, matched_line__isnull=True, ignored=False):
        best = None
        for l in book:
            if l.debit - l.credit != s.amount:
                continue
            gap = abs((l.entry.date - s.date).days)
            if gap <= days and (best is None or gap < best[0]):
                best = (gap, l)
        if best:
            s.matched_line = best[1]
            s.save(update_fields=["matched_line"])
            book.remove(best[1])
            n += 1
    return n


def post_statement_line(s, account, user):
    """Book a line seen only on the statement (for example an SMS charge) and match it."""
    with transaction.atomic():
        e = post(date=ledger.first_open_date(s.date), memo=f"Bank statement: {s.description}", reference=s.reference,
                 user=user, source=S.BANK, source_key=f"stmt:{s.pk}",
                 lines=[(s.bank.ledger, s.amount, 0), (account, 0, s.amount)])
        s.matched_line = e.lines.get(account=s.bank.ledger)
        s.save(update_fields=["matched_line"])
    return e


def reconciliation(bank, as_of=None):
    as_of = as_of or timezone.localdate()
    book = ledger.balance(bank.ledger, end=as_of)
    stmt_qs = StatementLine.objects.filter(bank=bank, date__lte=as_of)
    last = stmt_qs.exclude(balance__isnull=True).order_by("-date", "-id").first()
    stmt_balance = last.balance if last else None
    in_transit = [l for l in unmatched_book_lines(bank).filter(entry__date__lte=as_of)]
    deposits = sum((l.debit for l in in_transit), ZERO)
    payments = sum((l.credit for l in in_transit), ZERO)
    not_in_books = stmt_qs.filter(matched_line__isnull=True, ignored=False)
    unrecorded = sum((s.amount for s in not_in_books), ZERO)
    adjusted_stmt = (stmt_balance + deposits - payments) if stmt_balance is not None else None
    adjusted_book = book + unrecorded
    return {"as_of": as_of, "book": book, "statement": stmt_balance, "deposits": deposits, "payments": payments,
            "unrecorded": unrecorded, "adjusted_stmt": adjusted_stmt, "adjusted_book": adjusted_book,
            "difference": (adjusted_stmt - adjusted_book) if adjusted_stmt is not None else None,
            "in_transit": in_transit, "not_in_books": list(not_in_books)}


# ------------------------------------------------------------------ periods

def period(year, month):
    return FiscalPeriod.objects.get_or_create(year=year, month=month)[0]


def close_period(p, user):
    if p.end >= timezone.localdate():
        raise LedgerError("A month can be closed only after it has ended.")
    p.closed, p.closed_by, p.closed_at = True, user, timezone.now()
    p.save()


def reopen_period(p, user, reason):
    if not reason:
        raise LedgerError("Give a reason for reopening.")
    if JournalEntry.objects.filter(source=S.CLOSING, date__gte=p.start).exists():
        raise LedgerError("The year containing this month has been closed. Reverse the year-end closing first.")
    p.closed, p.note = False, f"Reopened by {user.email}: {reason}"[:255]
    p.save()


def fiscal_months(fy_start):
    return [add_months(fy_start, i) for i in range(12)]


def close_year(fy_start, user):
    """Move the year's income and expenses into retained surplus (ACC-18)."""
    cfg = FinanceSetting.load()
    s, e = cfg.fiscal_range(fy_start)
    for m in fiscal_months(s):
        if not FiscalPeriod.objects.filter(year=m.year, month=m.month, closed=True).exists():
            raise LedgerError(f"Close {m:%B %Y} first.")
    key = f"close:{s:%Y}"
    if JournalEntry.objects.filter(source_key=key).exists():
        raise LedgerError("This year is already closed.")
    sums = ledger.balances_by_account(s, e, exclude_closing=True)
    lines, surplus = [], ZERO
    for a in Account.objects.filter(type__in=["income", "expense"]):
        d, c = sums.get(a.pk, (ZERO, ZERO))
        net = d - c
        if net:
            lines.append((a, -net if net < 0 else 0, net if net > 0 else 0))
            surplus -= net
    lines.append(("retained", -surplus if surplus < 0 else 0, surplus if surplus > 0 else 0, None, "Net income of the year"))
    return post(date=e, memo=f"Year-end closing {cfg.fiscal_label(s)}", lines=lines, source=S.CLOSING,
                source_key=key, user=user, allow_closed=True)
