import csv
from datetime import timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.translation import gettext as _

from core.staff import staff_required

from . import ledger, ops, reports, rules
from .forms import (ExpenseForm, JournalHeadForm, JournalLineFormSet, PostStatementLineForm, SettlementForm,
                    StatementImportForm, VatDepositForm)
from .ledger import LedgerError
from .models import (Account, BankAccount, BankDeduction, FinanceSetting, FiscalPeriod, GatewayChargeRate,
                     GatewaySettlement, JournalEntry, RevenueSchedule, StatementLine)

VIEW = "accounting.view_finance"
POST = "accounting.post_journal"
CLOSE = "accounting.close_period"


def csv_response(name, header, rows):
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{name}.csv"'
    resp.write("\ufeff")
    w = csv.writer(resp)
    w.writerow(header)
    for r in rows:
        w.writerow(r)
    return resp


def wants_csv(request):
    return request.GET.get("format") == "csv"


def as_of_date(request):
    return parse_date(request.GET.get("as_of") or "") or timezone.localdate()


@staff_required(VIEW)
def dashboard(request):
    rng = reports.parse_range(request)
    st = reports.income_statement(rng["start"], rng["end"])
    collected = reports.money_collected(rng["start"], rng["end"])
    gw = reports.gateway_report(rng["start"], rng["end"])
    keys = ["gateway_clearing", "guest_funds", "host_payable", "vat_payable", "unearned_membership"]
    held = {k: ledger.natural(k) for k in keys}
    banks = [(b, ledger.natural(b.ledger)) for b in BankAccount.objects.filter(is_active=True)]
    return render(request, "accounting/dashboard.html", {
        "rng": rng, "st": st, "collected": collected, "gw": gw, "held": held, "banks": banks,
        "cash": sum((v for _b, v in banks), ledger.ZERO), "series": reports.monthly_series(12),
        "health": reports.health(), "recent": JournalEntry.objects.prefetch_related("lines")[:8],
        "own_money": sum((v for _b, v in banks), ledger.ZERO) + held["gateway_clearing"] - held["guest_funds"]
        - held["host_payable"] - held["vat_payable"]})


@staff_required(VIEW)
def journal(request):
    qs = JournalEntry.objects.prefetch_related("lines__account").all()
    src, q = request.GET.get("source", ""), request.GET.get("q", "").strip()
    if src:
        qs = qs.filter(source=src)
    if q:
        qs = qs.filter(Q(number__icontains=q) | Q(memo__icontains=q) | Q(reference__icontains=q))
    start, end = parse_date(request.GET.get("from") or ""), parse_date(request.GET.get("to") or "")
    if start:
        qs = qs.filter(date__gte=start)
    if end:
        qs = qs.filter(date__lte=end)
    if wants_csv(request):
        rows = []
        for e in qs[:5000]:
            for l in e.lines.all():
                rows.append([e.number, e.date, e.get_source_display(), e.memo, e.reference, l.account.code, l.account.name,
                             l.debit, l.credit, l.memo])
        return csv_response("journal", ["Entry", "Date", "Source", "Description", "Reference", "Account code", "Account",
                                        "Debit", "Credit", "Line note"], rows)
    page = Paginator(qs, 30).get_page(request.GET.get("page"))
    return render(request, "accounting/journal.html", {"page": page, "sources": JournalEntry.Source.choices,
                                                       "source": src, "q": q})


@staff_required(VIEW)
def entry(request, pk):
    e = get_object_or_404(JournalEntry.objects.prefetch_related("lines__account", "lines__party"), pk=pk)
    if request.method == "POST" and request.user.has_perm(POST):
        try:
            r = ledger.reverse_entry(e, request.user, request.POST.get("reason", "").strip() or "Correction")
            messages.success(request, _("Reversed with %(n)s.") % {"n": r.number})
            return redirect("accounting:entry", r.pk)
        except LedgerError as exc:
            messages.error(request, str(exc))
    return render(request, "accounting/entry.html", {"e": e, "can_reverse": request.user.has_perm(POST)
                                                     and not hasattr(e, "reversed_by") and e.source not in ("closing", "reversal")})


@staff_required(VIEW)
def account_ledger(request):
    rng = reports.parse_range(request)
    accounts = Account.objects.all()
    acc = accounts.filter(pk=request.GET.get("account")).first() or ledger.default_bank_ledger()
    data = reports.account_ledger(acc, rng["start"], rng["end"])
    if wants_csv(request):
        rows = [["", rng["start"], "Opening balance", "", "", "", data["opening"]]]
        rows += [[r["line"].entry.number, r["line"].entry.date, r["line"].entry.memo, r["line"].party or "",
                  r["line"].debit, r["line"].credit, r["balance"]] for r in data["rows"]]
        return csv_response(f"ledger-{acc.code}", ["Entry", "Date", "Description", "Member", "Debit", "Credit", "Balance"], rows)
    return render(request, "accounting/ledger.html", {"rng": rng, "acc": acc, "accounts": accounts, "data": data})


@staff_required(VIEW)
def trial_balance(request):
    as_of = as_of_date(request)
    tb = reports.trial_balance(as_of)
    if wants_csv(request):
        rows = [[r["account"].code, r["account"].name, r["account"].get_type_display(), r["debit"], r["credit"]] for r in tb["rows"]]
        rows.append(["", "Total", "", tb["debit"], tb["credit"]])
        return csv_response(f"trial-balance-{as_of}", ["Code", "Account", "Type", "Debit", "Credit"], rows)
    return render(request, "accounting/trial_balance.html", {"tb": tb, "as_of": as_of})


@staff_required(VIEW)
def income_statement(request):
    rng = reports.parse_range(request)
    st = reports.income_statement(rng["start"], rng["end"])
    if wants_csv(request):
        rows = [[r["account"].code, r["account"].name, r["amount"]] for r in st["income"]]
        rows += [["", "Less: fee refunds", -st["refunds"]], ["", "GROSS INCOME", st["gross"]]]
        for g, items in st["groups"].items():
            rows += [[r["account"].code, f'{g}: {r["account"].name}', -r["amount"]] for r in items]
        rows.append(["", "NET INCOME", st["net"]])
        return csv_response(f"income-statement-{rng['start']}-{rng['end']}", ["Code", "Line", "Amount (BDT)"], rows)
    return render(request, "accounting/income_statement.html", {"rng": rng, "st": st})


@staff_required(VIEW)
def balance_sheet(request):
    as_of = as_of_date(request)
    bs = reports.balance_sheet(as_of)
    if wants_csv(request):
        rows = []
        for typ in ("asset", "liability", "equity"):
            rows += [[typ.title(), r["account"].code, r["account"].name, r["amount"]] for r in bs["rows"][typ]]
        rows.append(["Equity", "", "Surplus not yet closed", bs["surplus"]])
        return csv_response(f"balance-sheet-{as_of}", ["Group", "Code", "Account", "Amount (BDT)"], rows)
    return render(request, "accounting/balance_sheet.html", {"bs": bs, "as_of": as_of})


@staff_required(VIEW)
def gateway(request):
    rng = reports.parse_range(request)
    gw = reports.gateway_report(rng["start"], rng["end"])
    if wants_csv(request):
        rows = [[r["p"].tran_id, timezone.localtime(r["p"].paid_at).strftime("%Y-%m-%d %H:%M"), r["p"].get_purpose_display(),
                 r["p"].method, r["p"].amount, r["rate"].name if r["rate"] else "", r["expected"],
                 "" if r["actual"] is None else r["actual"], "" if r["diff"] is None else r["diff"]] for r in gw["rows"]]
        return csv_response("sslcommerz-charges", ["Transaction", "Paid at", "Purpose", "Method", "Amount", "Rate",
                                                   "Expected charge", "Actual charge", "Difference"], rows)
    flagged = request.GET.get("flagged") == "1"
    rows = [r for r in gw["rows"] if r["flag"]] if flagged else gw["rows"]
    settlements = GatewaySettlement.objects.select_related("bank")[:10]
    return render(request, "accounting/gateway.html", {
        "rng": rng, "gw": gw, "rows": rows[:40], "more": max(0, len(rows) - 40), "flagged": flagged, "settlements": settlements,
        "rates": GatewayChargeRate.objects.all(), "clearing": ledger.natural("gateway_clearing")})


@staff_required(VIEW)
def vat(request):
    rng = reports.parse_range(request)
    data = reports.vat_report(rng["start"], rng["end"])
    if wants_csv(request):
        rows = [[r["month"].strftime("%B %Y"), r["collected"], r["refunded"], r["net"], r["deposited"]] for r in data["rows"]]
        return csv_response("vat", ["Month", "VAT collected", "VAT returned in refunds", "Net VAT", "Deposited"], rows)
    return render(request, "accounting/vat.html", {"rng": rng, "data": data, "cfg": FinanceSetting.load()})


@staff_required(VIEW)
def held(request):
    scheds = RevenueSchedule.objects.select_related("payment__profile").exclude(start__isnull=True)
    return render(request, "accounting/held.html", {
        "guests": reports.party_balances("guest_funds"), "hosts": reports.party_balances("host_payable"),
        "guest_total": ledger.natural("guest_funds"), "host_total": ledger.natural("host_payable"),
        "unearned": ledger.natural("unearned_membership"),
        "scheds": [s for s in scheds if s.remaining > 0][:50]})


@staff_required(VIEW)
def bank(request):
    if request.method == "POST" and request.user.has_perm(POST):
        d = get_object_or_404(BankDeduction, pk=request.POST.get("deduction"))
        try:
            rules.confirm_deduction(d, request.POST.get("actual") or "0", request.user)
            messages.success(request, _("Saved."))
        except (LedgerError, ValueError, ArithmeticError) as exc:
            messages.error(request, str(exc))
        return redirect("accounting:bank")
    banks = []
    for b in BankAccount.objects.filter(is_active=True).prefetch_related("rules"):
        banks.append({"b": b, "balance": ledger.natural(b.ledger), "rules": b.rules.all(),
                      "unmatched": b.statement_lines.filter(matched_line__isnull=True, ignored=False).count()})
    year_ago = timezone.localdate() - timedelta(days=400)
    deds = BankDeduction.objects.filter(due_date__gte=year_ago).select_related("rule__bank", "entry")
    today = timezone.localdate()
    upcoming = []
    for b in banks:
        for r in b["rules"]:
            if r.is_active:
                nxt = r.due_dates(today + timedelta(days=1), today + timedelta(days=400))
                if nxt:
                    base = ledger.natural(b["b"].ledger)
                    upcoming.append({"rule": r, "date": nxt[0], "estimate": r.compute(base)})
    upcoming.sort(key=lambda u: u["date"])
    return render(request, "accounting/bank.html", {"banks": banks, "deds": deds, "upcoming": upcoming})


@staff_required(VIEW)
def reconcile(request, pk):
    b = get_object_or_404(BankAccount, pk=pk)
    can = request.user.has_perm(POST)
    if request.method == "POST" and can:
        act = request.POST.get("action")
        try:
            if act == "import":
                f = StatementImportForm(request.POST, request.FILES)
                if f.is_valid():
                    c, s = ops.import_statement(b, f.cleaned_data["file"])
                    m = ops.auto_match(b)
                    messages.success(request, _("%(c)s lines imported, %(s)s already there, %(m)s matched.") % {"c": c, "s": s, "m": m})
            elif act == "auto":
                messages.success(request, _("%(m)s lines matched.") % {"m": ops.auto_match(b)})
            elif act in ("match", "ignore", "unmatch", "post"):
                s = get_object_or_404(StatementLine, pk=request.POST.get("line"), bank=b)
                if act == "match":
                    line = get_object_or_404(ledger.JournalLine, pk=request.POST.get("book"), account=b.ledger)
                    if line.debit - line.credit != s.amount:
                        raise LedgerError(_("The amounts are different."))
                    s.matched_line = line
                elif act == "ignore":
                    s.ignored = True
                elif act == "unmatch":
                    s.matched_line, s.ignored = None, False
                else:
                    f = PostStatementLineForm(request.POST)
                    if not f.is_valid():
                        raise LedgerError(_("Choose an account."))
                    ops.post_statement_line(s, f.cleaned_data["account"], request.user)
                    s.refresh_from_db()
                s.save()
        except (LedgerError, ValueError) as exc:
            messages.error(request, str(exc))
        return redirect("accounting:reconcile", b.pk)
    rec = ops.reconciliation(b, as_of_date(request))
    lines = b.statement_lines.select_related("matched_line__entry").order_by("-date", "-id")[:100]
    return render(request, "accounting/reconcile.html", {
        "b": b, "rec": rec, "lines": lines, "import_form": StatementImportForm(), "post_form": PostStatementLineForm(),
        "book_open": list(ops.unmatched_book_lines(b)[:200]), "can": can})


@staff_required(POST)
def record(request, kind="expense"):
    forms_by = {"expense": ExpenseForm, "settlement": SettlementForm, "vat": VatDepositForm}
    if kind not in forms_by and kind != "journal":
        kind = "expense"
    form = formset = None
    if kind == "journal":
        form = JournalHeadForm(request.POST or None)
        formset = JournalLineFormSet(request.POST or None, prefix="l")
    else:
        initial = {}
        if kind == "settlement":
            initial["amount"] = max(ledger.natural("gateway_clearing"), ledger.ZERO) or None
        if kind == "vat":
            initial["amount"] = max(ledger.natural("vat_payable"), ledger.ZERO) or None
        form = forms_by[kind](request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid() and (formset is None or formset.is_valid()):
        try:
            d = form.cleaned_data
            if kind == "expense":
                e = ops.record_expense(d, request.user)
            elif kind == "settlement":
                e = ops.record_settlement(d, request.user)
            elif kind == "vat":
                e = ops.record_vat_deposit(d, request.user)
            else:
                e = ops.record_journal(d, [f.cleaned_data for f in formset.forms if f.cleaned_data], request.user)
            messages.success(request, _("Posted as %(n)s.") % {"n": e.number})
            return redirect("accounting:entry", e.pk)
        except LedgerError as exc:
            messages.error(request, str(exc))
    return render(request, "accounting/record.html", {"kind": kind, "form": form, "formset": formset,
                                                      "clearing": ledger.natural("gateway_clearing"),
                                                      "vat_due": ledger.natural("vat_payable")})


@staff_required(VIEW)
def periods(request):
    cfg = FinanceSetting.load()
    today = timezone.localdate()
    if request.method == "POST":
        if not request.user.has_perm(CLOSE):
            messages.error(request, _("You cannot close periods."))
            return redirect("accounting:periods")
        act = request.POST.get("action")
        try:
            if act == "close_year":
                fy = parse_date(request.POST.get("fy"))
                e = ops.close_year(fy, request.user)
                messages.success(request, _("Year closed with %(n)s.") % {"n": e.number})
            else:
                p = ops.period(int(request.POST["year"]), int(request.POST["month"]))
                if act == "close":
                    rules.recognize_revenue(min(p.end, today - timedelta(days=1)))
                    ops.close_period(p, request.user)
                    messages.success(request, _("%(p)s closed.") % {"p": p})
                elif act == "reopen":
                    ops.reopen_period(p, request.user, request.POST.get("reason", "").strip())
                    messages.success(request, _("%(p)s reopened.") % {"p": p})
        except (LedgerError, ValueError, KeyError) as exc:
            messages.error(request, str(exc))
        return redirect("accounting:periods")
    years = []
    fy_s, _e = cfg.fiscal_range(today)
    for start in (fy_s, reports.add_months(fy_s, -12)):
        months = []
        for m in ops.fiscal_months(start):
            p = FiscalPeriod.objects.filter(year=m.year, month=m.month).first()
            months.append({"d": m, "p": p, "closed": bool(p and p.closed), "ended": reports.month_end(m) < today,
                           "entries": JournalEntry.objects.filter(date__year=m.year, date__month=m.month).count()})
        years.append({"start": start, "label": cfg.fiscal_label(start), "months": months,
                      "all_closed": all(x["closed"] for x in months),
                      "closing": JournalEntry.objects.filter(source_key=f"close:{start:%Y}").first()})
    return render(request, "accounting/periods.html", {"years": years, "can_close": request.user.has_perm(CLOSE)})
