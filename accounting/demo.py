"""Demo books: rates, a bank account with deduction rules, and about 18 months of history."""
import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.utils import timezone

from accounts.models import Profile, User
from payments.models import Payment, Plan, Refund
from payments.sslcommerz import MOCK_METHODS

from . import ledger, ops, rules
from .models import (BankAccount, BankDeductionRule, FinanceSetting, FiscalPeriod, GatewayChargeRate, JournalEntry,
                     StatementLine)
from .reports import add_months, month_end

START = date(2025, 7, 1)
NAMES = ["Abdul Karim", "Shirin Akter", "Mahmudul Hasan", "Tahmina Begum", "Rafiqul Islam", "Nasima Khatun",
         "Jahangir Alam", "Sharmin Sultana", "Mizanur Rahman", "Ayesha Siddiqua", "Habibur Rahman", "Rokeya Parvin",
         "Shahidul Haque", "Farzana Yasmin", "Anwar Hossain", "Kamrun Nahar"]
SLABS = "100000 0\n500000 150\n1000000 500\n10000000 3000\n50000000 15000\n* 40000"


def setup():
    ledger.ensure_chart()
    FinanceSetting.load()
    if not GatewayChargeRate.objects.exists():
        for name, kw, pct, default in [("Local cards", "visa,master,amex,nexus", "2.50", False),
                                       ("bKash", "bkash", "1.85", False), ("Nagad", "nagad", "1.50", False),
                                       ("Other mobile banking", "dbblmobile,rocket,upay,tap", "1.75", False),
                                       ("Internet banking", "ibbl,internet,cellfin", "1.80", False),
                                       ("Any other method", "", "2.50", True)]:
            GatewayChargeRate.objects.create(name=name, keywords=kw, pct=Decimal(pct), effective_from=START, is_default=default)
    if not BankAccount.objects.exists():
        b = BankAccount(name="Operating account", bank_name="Dutch-Bangla Bank", branch="Purbachal New Town",
                        account_number="1271100045678", opened_on=START, is_default=True, ledger=ledger.acct("bank_main"))
        b.save()
        acc = ledger.acct("bank_main")
        acc.name = "Bank: Dutch-Bangla Bank operating account"
        acc.save(update_fields=["name"])
        R = BankDeductionRule
        R.objects.create(bank=b, name="Account maintenance fee", kind="charge", method="fixed", amount=Decimal("500"),
                         frequency="half", month=6, day=31, vat_pct=Decimal("15"), expense_account=ledger.acct("bank_charges"))
        R.objects.create(bank=b, name="Excise duty", kind="charge", method="slab", slabs=SLABS, base="max",
                         frequency="yearly", month=12, day=31, expense_account=ledger.acct("excise_duty"),
                         notes="Slabs from the Finance Act; update when the rates change.")
        R.objects.create(bank=b, name="SMS alert charge", kind="charge", method="fixed", amount=Decimal("300"),
                         frequency="yearly", month=6, day=31, vat_pct=Decimal("15"), expense_account=ledger.acct("bank_charges"))
        R.objects.create(bank=b, name="Interest on SND balance", kind="interest", method="percent", pct=Decimal("1.25"),
                         base="average", frequency="half", month=6, day=31, tax_pct=Decimal("10"),
                         notes="2.5% a year, paid every 6 months; 10% tax deducted at source.")


def _members():
    out = []
    for i, name in enumerate(NAMES, start=1):
        email = f"member{i:02d}@members.demo"
        u = User.objects.filter(email=email).first() or User.objects.create_user(
            email=email, mobile=f"0181{i:07d}", password=None, full_name=name, email_verified=True, mobile_verified=True)
        u.set_unusable_password()
        u.save()
        p, _c = Profile.objects.get_or_create(user=u, kind="owner", defaults={
            "display_name": name, "status": Profile.Status.ACTIVE, "is_verified": True, "sector": f"Sector {1 + i % 18}",
            "valid_until": timezone.now() + timedelta(days=90 + i * 10)})
        v, _c = Profile.objects.get_or_create(user=u, kind="visitor", defaults={
            "display_name": name, "status": Profile.Status.ACTIVE, "is_verified": True,
            "valid_until": timezone.now() + timedelta(days=60 + i * 5)})
        out.append((p, v))
    return out


def _aware(d, rnd):
    return timezone.make_aware(datetime.combine(d, time(9 + rnd.randint(0, 11), rnd.randint(0, 59))))


def _pay(profile, purpose, amount, when, method, plan=None, desc=""):
    store = None
    if method not in ("Waiver", "Offline deposit"):
        rate = MOCK_METHODS.get(method, ("Card", Decimal("2.50")))[1]
        store = (amount * (Decimal(100) - rate) / Decimal(100)).quantize(Decimal("0.01"))
    p = Payment(user=profile.user, profile=profile, purpose=purpose, plan=plan, list_amount=amount, amount=amount,
                description=desc, status=Payment.Status.PAID, gateway_mode="mock", method=method, store_amount=store,
                card_brand=MOCK_METHODS.get(method, ("Card",))[0].upper(), paid_at=when, applied=True,
                gateway_data={"demo_history": True})
    p.save()
    p.assign_receipt_no()
    p.save(update_fields=["receipt_no"])
    return p


def history(admin, months=None):
    if JournalEntry.objects.filter(source=JournalEntry.Source.OPENING).exists():
        return False
    rnd = random.Random(2025)
    today = timezone.localdate()
    yesterday = today - timedelta(days=1)
    bank = BankAccount.objects.get(is_default=True)
    S = JournalEntry.Source
    ledger.post(date=START, memo="Authority fund placed for the platform launch", source=S.OPENING, user=admin,
                lines=[(bank.ledger, Decimal("2500000"), 0), ("capital", 0, Decimal("2500000"))], source_key="opening")
    members = _members()
    plans = {k: Plan.objects.filter(kind=k, is_default=True).first() for k in ("owner", "visitor", "developer")}
    methods = list(MOCK_METHODS)
    weights = [30, 12, 26, 14, 6, 12]
    all_months = []
    m = START
    while m <= today:
        all_months.append(m)
        m = add_months(m, 1)
    if months:
        all_months = all_months[-months:]
    regs_by_month = {}
    for i, m in enumerate(all_months):
        last = min(month_end(m), yesterday)
        span = (last - m).days + 1
        if span <= 0:
            continue
        scale = Decimal(span) / Decimal((month_end(m) - m).days + 1)
        growth = 0.55 + 0.45 * min(1, i / 8)

        def n(base):
            return max(0, round(base * growth * float(scale) * rnd.uniform(0.8, 1.2)))

        def day():
            return m + timedelta(days=rnd.randint(0, span - 1))

        owners = n(12)
        regs_by_month[m] = owners
        for _ in range(owners):
            p, _v = rnd.choice(members)
            _pay(p, "registration", plans["owner"].registration_fee, _aware(day(), rnd),
                 rnd.choices(methods, weights)[0], plans["owner"], "Registration: Owner account (demo history)")
        prev = regs_by_month.get(add_months(m, -12), 0)
        for _ in range(round(prev * 0.6)):
            p, _v = rnd.choice(members)
            _pay(p, "renewal", plans["owner"].renewal_fee, _aware(day(), rnd), rnd.choices(methods, weights)[0],
                 plans["owner"], "Renewal: Owner account (demo history)")
        for _ in range(n(25)):
            _p, v = rnd.choice(members)
            _pay(v, "registration", plans["visitor"].registration_fee, _aware(day(), rnd),
                 rnd.choices(methods, weights)[0], plans["visitor"], "Registration: Visitor account (demo history)")
        for k in range(n(30)):
            p, _v = rnd.choice(members)
            emergency = rnd.random() < 0.15
            pay = _pay(p, "service_fee", Decimal("500" if emergency else "250"), _aware(day(), rnd),
                       rnd.choices(methods, weights)[0], desc=("Emergency service request" if emergency else
                                                               "Service request fee") + " (demo history)")
            if k == 0 and i % 2 == 1:  # now and then nobody answers and the fee is refunded
                Refund.objects.create(payment=pay, amount=pay.amount, reason="No shop answered in time",
                                      status=Refund.Status.COMPLETED, completed_at=pay.paid_at + timedelta(hours=26))
                Payment.objects.filter(pk=pay.pk).update(status=Payment.Status.REFUNDED)
        if m.month == 9:
            dev = Profile.objects.filter(kind="developer", user__email__endswith="@demo.local").first()
            if dev:
                _pay(dev, "renewal", plans["developer"].renewal_fee, _aware(m + timedelta(days=4), rnd),
                     "IBBL-Islami Bank", plans["developer"], "Renewal: Developer company (demo history)")
        # running costs
        for d, acc, amt, payee, memo in [
            (5, "it_hosting", 7500, "Cloud host and SMS gateway", "Hosting, e-mail and SMS"),
            (10, "office", 6000 + rnd.randint(0, 1500), "Jolshiri estate office", "Office supplies and utilities"),
            (28, "salaries", 20000, "Platform support staff", "Salaries for support and verification staff")]:
            when = m.replace(day=d)
            if when <= yesterday:
                ops.record_expense({"date": when, "account": ledger.acct(acc), "bank": bank, "amount": Decimal(amt),
                                    "payee": payee, "memo": memo, "reference": f"V-{when:%y%m}-{d:02d}"}, admin)
        # settlement of last month's gateway money and last month's VAT
        prev_end = m - timedelta(days=1)
        if prev_end >= START:
            due = ledger.natural("gateway_clearing", end=prev_end)
            if due > 0 and m.replace(day=3) <= yesterday:
                ops.record_settlement({"date": m.replace(day=3), "bank": bank, "amount": due,
                                       "reference": f"SSLCZ-STL-{prev_end:%Y%m}"}, admin)
            vat = ledger.natural("vat_payable", end=prev_end)
            if vat > 0 and m.replace(day=15) <= yesterday:
                ops.record_vat_deposit({"date": m.replace(day=15), "bank": bank, "amount": vat,
                                        "reference": f"TR-{prev_end:%Y%m}-{rnd.randint(1000, 9999)}",
                                        "period": prev_end.strftime("%B %Y")}, admin)
    rules.backfill()
    rules.recognize_revenue(yesterday)
    rules.apply_due_deductions(today)
    # Most past deductions match the statement; leave the latest to be checked.
    from .models import BankDeduction
    for d in BankDeduction.objects.order_by("due_date")[:4]:
        rules.confirm_deduction(d, d.expected_total, admin)
    # Close the books up to two months ago, and the last fiscal year.
    cfg = FinanceSetting.load()
    last_closed = add_months(today.replace(day=1), -2)
    m = all_months[0]
    while m <= last_closed:
        ops.close_period(ops.period(m.year, m.month), admin)
        m = add_months(m, 1)
    fy_prev = cfg.fiscal_year_of(cfg.fiscal_year_of(today) - timedelta(days=1))
    if fy_prev >= START and all(FiscalPeriod.objects.filter(year=x.year, month=x.month, closed=True).exists()
                                for x in ops.fiscal_months(fy_prev)):
        ops.close_year(fy_prev, admin)
    _statement(bank, today)
    return True


def _statement(bank, today):
    """A bank statement for the last six weeks, as the bank would send it."""
    start = today - timedelta(days=45)
    end = today - timedelta(days=6)
    bal = ledger.balance(bank.ledger, end=start - timedelta(days=1))
    lines = list(ledger.lines_qs(start, end).filter(account=bank.ledger).select_related("entry")
                 .order_by("entry__date", "id"))
    extra = [(end - timedelta(days=3), "SMS ALERT CHG Q4 INCL VAT", "", Decimal("-115.00"))]
    rows = [(l.entry.date, l.entry.memo.upper()[:60], l.entry.reference, l.debit - l.credit) for l in lines] + extra
    rows.sort(key=lambda r: r[0])
    for d, desc, ref, amt in rows:
        bal += amt
        StatementLine.objects.create(bank=bank, date=d, description=desc, reference=ref, amount=amt, balance=bal)
    ops.auto_match(bank)
