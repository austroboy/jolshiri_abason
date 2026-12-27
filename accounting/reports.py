"""Figures for the finance desk (SRS ACC-19..ACC-24)."""
import calendar
from collections import OrderedDict
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from payments.models import Payment

from . import ledger
from .models import ZERO, Account, FinanceSetting, JournalEntry, JournalLine
from .rules import PAID_STATES, OFFLINE, actual_charge, expected_charge

CHARGE_KEYS = ("gateway_charges",)
BANK_KEYS = ("bank_charges", "excise_duty")


def month_start(d):
    return d.replace(day=1)


def month_end(d):
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def add_months(d, n):
    m = d.month - 1 + n
    y = d.year + m // 12
    m = m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def presets(today=None):
    today = today or timezone.localdate()
    cfg = FinanceSetting.load()
    fy_s, fy_e = cfg.fiscal_range(today)
    lfy_s, lfy_e = cfg.fiscal_range(fy_s - timedelta(days=1))
    lm = month_start(today) - timedelta(days=1)
    return OrderedDict([
        ("month", (_("This month"), month_start(today), month_end(today))),
        ("last_month", (_("Last month"), month_start(lm), lm)),
        ("fy", (cfg.fiscal_label(today), fy_s, fy_e)),
        ("last_fy", (cfg.fiscal_label(lfy_s), lfy_s, lfy_e)),
    ])


def parse_range(request, default="fy"):
    """Read ?preset= or ?from=&to= from the request."""
    from django.utils.dateparse import parse_date
    ps = presets()
    key = request.GET.get("preset") or ""
    start, end = parse_date(request.GET.get("from") or ""), parse_date(request.GET.get("to") or "")
    if key in ps or not (start and end):
        key = key if key in ps else default
        label, start, end = ps[key]
    else:
        key = "custom"
        if start > end:
            start, end = end, start
        label = f"{start:%d %b %Y} – {end:%d %b %Y}"
    return {"start": start, "end": end, "label": label, "key": key, "presets": ps}


# ------------------------------------------------------------------ statements

def trial_balance(end, start=None):
    sums = ledger.balances_by_account(start, end)
    rows, td, tc = [], ZERO, ZERO
    for a in Account.objects.all():
        d, c = sums.get(a.pk, (ZERO, ZERO))
        if d == c == 0:
            continue
        net = d - c
        rows.append({"account": a, "debit": net if net > 0 else ZERO, "credit": -net if net < 0 else ZERO})
        td += max(net, ZERO)
        tc += max(-net, ZERO)
    return {"rows": rows, "debit": td, "credit": tc, "balanced": td == tc}


def income_statement(start, end):
    sums = ledger.balances_by_account(start, end, exclude_closing=True)

    def nat(a):
        d, c = sums.get(a.pk, (ZERO, ZERO))
        return (d - c) if a.debit_normal else (c - d)

    refunds = ledger.acct("fee_refunds")
    income = [{"account": a, "amount": nat(a)} for a in Account.objects.filter(type="income").exclude(pk=refunds.pk)]
    income = [r for r in income if r["amount"]]
    refund_amt = -nat(refunds)
    total_income = sum((r["amount"] for r in income), ZERO)
    gross = total_income - refund_amt
    groups = OrderedDict([("SSLCommerz charges", []), ("Bank deductions", []), ("Running costs", [])])
    for a in Account.objects.filter(type="expense"):
        amt = nat(a)
        if not amt:
            continue
        g = "SSLCommerz charges" if a.system_key in CHARGE_KEYS else "Bank deductions" if a.system_key in BANK_KEYS \
            else "Running costs"
        groups[g].append({"account": a, "amount": amt})
    group_totals = OrderedDict((g, sum((r["amount"] for r in rs), ZERO)) for g, rs in groups.items())
    expenses = sum(group_totals.values(), ZERO)
    net = gross - expenses
    return {"income": income, "total_income": total_income, "refunds": refund_amt, "gross": gross,
            "groups": groups, "group_totals": group_totals, "expenses": expenses, "net": net,
            "after_charges": gross - group_totals["SSLCommerz charges"],
            "after_bank": gross - group_totals["SSLCommerz charges"] - group_totals["Bank deductions"],
            "margin": (net / gross * 100).quantize(Decimal("0.1")) if gross else None}


def balance_sheet(as_of):
    cfg = FinanceSetting.load()
    sums = ledger.balances_by_account(None, as_of)
    out = {}
    for typ in ("asset", "liability", "equity"):
        rows = []
        for a in Account.objects.filter(type=typ):
            d, c = sums.get(a.pk, (ZERO, ZERO))
            amt = (d - c) if a.debit_normal else (c - d)
            if amt or a.system_key in ("gateway_clearing", "guest_funds", "host_payable", "vat_payable",
                                       "unearned_membership", "capital", "retained"):
                rows.append({"account": a, "amount": amt})
        out[typ] = rows
    # Income and expense not yet closed into retained surplus.
    inc = exp = ZERO
    for a in Account.objects.filter(type__in=["income", "expense"]):
        d, c = sums.get(a.pk, (ZERO, ZERO))
        if a.type == "income":
            inc += c - d
        else:
            exp += d - c
    surplus = inc - exp
    totals = {k: sum((r["amount"] for r in v), ZERO) for k, v in out.items()}
    totals["equity_all"] = totals["equity"] + surplus
    totals["le"] = totals["liability"] + totals["equity_all"]
    return {"rows": out, "totals": totals, "surplus": surplus, "balanced": totals["asset"] == totals["le"],
            "fy_label": cfg.fiscal_label(as_of)}


def monthly_series(months=12, today=None):
    today = today or timezone.localdate()
    first = add_months(month_start(today), -(months - 1))
    out = []
    for i in range(months):
        s = add_months(first, i)
        st = income_statement(s, month_end(s))
        out.append({"label": date_format(s, "M"), "year": s.year, "gross": st["gross"], "net": st["net"],
                    "charges": st["group_totals"]["SSLCommerz charges"], "bank": st["group_totals"]["Bank deductions"]})
    peak = max([max(r["gross"], abs(r["net"])) for r in out] + [Decimal(1)])
    for r in out:
        r["gross_pct"] = int(max(r["gross"], 0) / peak * 100)
        r["net_pct"] = int(max(r["net"], 0) / peak * 100)
        r["loss"] = r["net"] < 0
    return out


def money_collected(start, end):
    qs = Payment.objects.filter(status__in=PAID_STATES, paid_at__date__gte=start, paid_at__date__lte=end)
    by = qs.values("purpose").annotate(s=Sum("amount"))
    labels = dict(Payment.Purpose.choices)
    rows = [{"purpose": labels.get(r["purpose"], r["purpose"]), "amount": Decimal(r["s"]).quantize(Decimal("0.01"))}
            for r in by]
    return {"rows": rows, "total": sum((r["amount"] for r in rows), ZERO), "count": qs.count()}


def gateway_report(start, end, alert=None):
    alert = FinanceSetting.load().charge_alert_bdt if alert is None else alert
    qs = Payment.objects.filter(status__in=PAID_STATES, paid_at__date__gte=start, paid_at__date__lte=end)\
        .exclude(method__in=OFFLINE).select_related("profile").order_by("-paid_at")
    rows, groups = [], OrderedDict()
    for p in qs:
        rate, exp = expected_charge(p)
        act = actual_charge(p)
        diff = (act - exp) if act is not None else None
        flag = diff is not None and abs(diff) > alert
        rows.append({"p": p, "rate": rate, "expected": exp, "actual": act, "diff": diff, "flag": flag})
        g = groups.setdefault(rate.name if rate else "No rate set", {"count": 0, "amount": ZERO, "expected": ZERO,
                                                                     "actual": ZERO, "rate": rate})
        g["count"] += 1
        g["amount"] += p.amount
        g["expected"] += exp
        g["actual"] += act if act is not None else exp
    for g in groups.values():
        g["diff"] = g["actual"] - g["expected"]
        g["eff_pct"] = (g["actual"] / g["amount"] * 100).quantize(Decimal("0.01")) if g["amount"] else ZERO
    tot = {k: sum((g[k] for g in groups.values()), ZERO) for k in ("amount", "expected", "actual")}
    tot["diff"] = tot["actual"] - tot["expected"]
    tot["count"] = len(rows)
    tot["flags"] = sum(1 for r in rows if r["flag"])
    return {"rows": rows, "groups": groups, "total": tot}


def vat_report(start, end):
    vat = ledger.acct("vat_payable")
    out, s = [], month_start(start)
    while s <= end:
        e = min(month_end(s), end)
        qs = JournalLine.objects.filter(account=vat, entry__date__gte=max(s, start), entry__date__lte=e)
        collected = qs.exclude(entry__source__in=["vat", "refund"]).aggregate(c=Sum("credit"), d=Sum("debit"))
        q2 = Decimal("0.01")
        refunded = Decimal(qs.filter(entry__source="refund").aggregate(d=Sum("debit"))["d"] or 0).quantize(q2)
        deposited = Decimal(qs.filter(entry__source="vat").aggregate(d=Sum("debit"))["d"] or 0).quantize(q2)
        col = Decimal((collected["c"] or ZERO) - (collected["d"] or ZERO)).quantize(q2)
        out.append({"month": s, "collected": col, "refunded": refunded, "net": col - refunded, "deposited": deposited})
        s = add_months(s, 1)
    tot = {k: sum((r[k] for r in out), ZERO) for k in ("collected", "refunded", "net", "deposited")}
    return {"rows": out, "total": tot, "balance": ledger.natural(vat, end=end)}


def account_ledger(account, start, end):
    opening = ledger.balance(account, end=start - timedelta(days=1))
    sign = 1 if account.debit_normal else -1
    run = opening
    rows = []
    for l in JournalLine.objects.filter(account=account, entry__date__gte=start, entry__date__lte=end)\
            .select_related("entry", "party").order_by("entry__date", "entry_id", "id"):
        run += l.debit - l.credit
        rows.append({"line": l, "balance": run * sign})
    return {"opening": opening * sign, "closing": run * sign, "rows": rows,
            "debit": sum((r["line"].debit for r in rows), ZERO), "credit": sum((r["line"].credit for r in rows), ZERO)}


def party_balances(key):
    """Balance owed per member on a liability account (guest money held, host payables)."""
    a = ledger.acct(key)
    rows = JournalLine.objects.filter(account=a, party__isnull=False).values("party", "party__display_name",
                                                                              "party__user__full_name")\
        .annotate(d=Sum("debit"), c=Sum("credit"))
    out = []
    for r in rows:
        amt = Decimal((r["c"] or ZERO) - (r["d"] or ZERO)).quantize(Decimal("0.01"))
        if amt:
            out.append({"party_id": r["party"], "name": r["party__display_name"] or r["party__user__full_name"],
                        "amount": amt})
    return sorted(out, key=lambda r: -r["amount"])


def health():
    """Things finance staff should look at today."""
    from .models import FiscalPeriod, StatementLine
    today = timezone.localdate()
    posted = set(JournalEntry.objects.filter(source_key__startswith="pay:").values_list("source_key", flat=True))
    unposted = [p for p in Payment.objects.filter(status__in=PAID_STATES, amount__gt=0).only("pk")
                if f"pay:{p.pk}" not in posted]
    last_month = month_start(today) - timedelta(days=1)
    open_old = not FiscalPeriod.objects.filter(year=last_month.year, month=last_month.month, closed=True).exists()
    return {"unposted": len(unposted), "risk_hold": Payment.objects.filter(status="risk_hold").count(),
            "unmatched": StatementLine.objects.filter(matched_line__isnull=True, ignored=False).count(),
            "last_month_open": open_old, "last_month": last_month}
