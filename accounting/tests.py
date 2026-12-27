import io
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from payments.models import Payment, Refund
from stays import services as stays
from stays import tests as stay_tests
member = stay_tests.member

from . import ledger, ops, reports, rules
from .ledger import LedgerError, natural
from .models import (BankAccount, BankDeductionRule, FinanceSetting, FiscalPeriod, GatewayChargeRate, JournalEntry,
                     RevenueSchedule, StatementLine)

D = Decimal


def paid(profile, purpose, amount, when=None, method="BKASH-BKash", store=None):
    return Payment.objects.create(user=profile.user, profile=profile, purpose=purpose, list_amount=amount, amount=amount,
                                  description=f"{purpose} test", status="paid", method=method,
                                  store_amount=store if store is not None else (amount * D("0.9815")).quantize(D("0.01")),
                                  paid_at=when or timezone.now(), applied=True)


def balanced():
    tb = reports.trial_balance(timezone.localdate() + timedelta(days=400))
    return tb["balanced"]


class PostingTests(TestCase):
    def setUp(self):
        ledger.ensure_chart()
        self.u, self.p = member("owner")
        GatewayChargeRate.objects.create(name="bKash", keywords="bkash", pct=D("1.85"), effective_from=date(2020, 1, 1))
        GatewayChargeRate.objects.create(name="Other", pct=D("2.5"), effective_from=date(2020, 1, 1), is_default=True)

    def test_registration_is_deferred_with_vat_and_actual_charge(self):
        p = paid(self.p, "registration", D("3000"))
        e = JournalEntry.objects.get(source_key=f"pay:{p.pk}")
        self.assertEqual(e.total, D("3000.00"))
        self.assertEqual(natural("gateway_clearing"), D("2944.50"))
        self.assertEqual(natural("gateway_charges"), D("55.50"))
        self.assertEqual(natural("vat_payable"), D("391.30"))  # 3000 x 15/115
        self.assertEqual(natural("unearned_membership"), D("2608.70"))
        self.assertEqual(natural("membership_income"), 0)
        self.assertTrue(RevenueSchedule.objects.filter(payment=p).exists())
        p.save()  # saving again posts nothing new
        self.assertEqual(JournalEntry.objects.count(), 1)
        self.assertTrue(balanced())

    def test_expected_charge_and_difference(self):
        p = paid(self.p, "service_fee", D("1000"), method="IBBL-Islami Bank", store=D("980"))
        rate, exp = rules.expected_charge(p)
        self.assertEqual((rate.name, exp, rules.actual_charge(p)), ("Other", D("25.00"), D("20.00")))
        rep = reports.gateway_report(timezone.localdate(), timezone.localdate())
        self.assertEqual(rep["total"]["diff"], D("-5.00"))
        self.assertEqual(rep["total"]["flags"], 1)

    def test_income_not_deferred_when_setting_off(self):
        cfg = FinanceSetting.load()
        cfg.defer_membership, cfg.vat_on_membership = False, False
        cfg.save()
        paid(self.p, "registration", D("3000"))
        self.assertEqual(natural("membership_income"), D("3000.00"))

    def test_service_fee_refund_reverses_vat_and_income(self):
        p = paid(self.p, "service_fee", D("230"))
        Refund.objects.create(payment=p, amount=D("230"), reason="No shop", status="completed", completed_at=timezone.now())
        self.assertEqual(natural("vat_payable"), 0)
        self.assertEqual(natural("service_fee_income") - natural("fee_refunds") * -1, 0)
        st = reports.income_statement(timezone.localdate(), timezone.localdate())
        self.assertEqual(st["gross"], 0)
        self.assertEqual(natural("gateway_clearing"), D("225.74") - D("230"))
        self.assertTrue(balanced())

    def test_refund_of_registration_comes_out_of_unearned(self):
        p = paid(self.p, "registration", D("1150"))
        Refund.objects.create(payment=p, amount=D("575"), reason="Rejected", status="completed", completed_at=timezone.now())
        s = RevenueSchedule.objects.get(payment=p)
        self.assertEqual(s.refunded, D("500.00"))
        self.assertEqual(natural("unearned_membership"), D("500.00"))
        self.assertEqual(natural("fee_refunds"), 0)

    def test_revenue_recognized_by_month_end(self):
        start = date(2026, 1, 1)
        p = paid(self.p, "registration", D("3650"), when=timezone.make_aware(timezone.datetime(2026, 1, 1, 10)))
        s = RevenueSchedule.objects.get(payment=p)
        s.start, s.end = start, start + timedelta(days=365)
        s.save()
        rules.recognize_revenue(date(2026, 3, 15))
        net = D("3650") - (D("3650") * 15 / 115).quantize(D("0.01"))
        entries = JournalEntry.objects.filter(source="recognition").order_by("date")
        self.assertEqual([e.date for e in entries], [date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 15)])
        s.refresh_from_db()
        self.assertEqual(s.recognized, (net * 74 / 365).quantize(D("0.01")))
        self.assertEqual(rules.recognize_revenue(date(2026, 3, 15)), 0)  # nothing twice


class StayBooksTests(TestCase):
    setUp, pay, book = stay_tests.StayTests.setUp, stay_tests.StayTests.pay, stay_tests.StayTests.book

    def test_stay_money_moves_from_guest_to_host_and_commission(self):
        ci = timezone.localdate() + timedelta(days=10)
        b = self.book(ci, nights=2)
        self.assertEqual(natural("guest_funds"), b.total_paid)
        b.status, b.released_at = "checked_in", timezone.now()
        b.save()
        self.assertEqual(natural("host_payable"), b.host_share)
        comm_net = natural("stay_commission")
        self.assertEqual(comm_net + natural("vat_payable"), b.commission)
        self.assertEqual(natural("guest_funds"), b.deposit)
        # the deposit is partly claimed by the host, the rest refunded
        b.status = "completed"
        b.deposit_claim = D("1000")
        b.save()
        stays.settle_claim(b, D("1000"), self.hu)
        b.refresh_from_db()
        self.assertEqual(natural("host_payable"), b.host_share)
        self.assertEqual(natural("guest_funds"), 0)
        rules.sync_booking(b)  # nothing left to post
        self.assertTrue(balanced())


class BankTests(TestCase):
    def setUp(self):
        ledger.ensure_chart()
        self.bank = BankAccount.objects.create(name="Ops", bank_name="DBBL", account_number="123", is_default=True,
                                               opened_on=date(2026, 1, 1))
        ledger.post(date=date(2026, 1, 2), memo="fund", source="opening",
                    lines=[(self.bank.ledger, D("600000"), 0), ("capital", 0, D("600000"))])
        ledger.post(date=date(2026, 3, 1), memo="spend", source="expense",
                    lines=[("office", D("200000"), 0), (self.bank.ledger, 0, D("200000"))])

    def test_excise_slab_uses_highest_balance(self):
        r = BankDeductionRule.objects.create(bank=self.bank, name="Excise", method="slab", base="max", frequency="yearly",
                                             month=12, day=31, slabs="100000 0\n500000 150\n1000000 500\n* 3000",
                                             expense_account=ledger.acct("excise_duty"))
        self.assertEqual(r.due_dates(date(2026, 1, 1), date(2026, 12, 31)), [date(2026, 12, 31)])
        d = rules.apply_deduction(r, date(2026, 12, 31))
        self.assertEqual((d.base_amount, d.amount), (D("600000.00"), D("500.00")))  # not today's 4 lakh
        self.assertEqual(natural("excise_duty"), D("500.00"))
        self.assertIsNone(rules.apply_deduction(r, date(2026, 12, 31)))

    def test_fee_with_vat_interest_with_tax_and_adjustment(self):
        fee = BankDeductionRule.objects.create(bank=self.bank, name="Maintenance", amount=D("500"), frequency="half",
                                               month=6, day=31, vat_pct=D("15"))
        intr = BankDeductionRule.objects.create(bank=self.bank, name="Interest", kind="interest", method="percent",
                                                pct=D("1"), base="on_date", frequency="half", month=6, day=31, tax_pct=D("10"))
        self.assertEqual(rules.apply_due_deductions(date(2026, 7, 1)), 2)
        self.assertEqual(natural("bank_charges"), D("575.00"))
        self.assertEqual(natural("interest_income"), D("3994.25"))  # balance after the fee taken the same day
        self.assertEqual(natural("advance_tax"), D("399.43"))
        d = fee.deductions.get()
        rules.confirm_deduction(d, D("600"), None)
        self.assertEqual(natural("bank_charges"), D("600.00"))
        self.assertTrue(balanced())

    def test_statement_import_match_and_post(self):
        csv = ("Date,Description,Debit,Credit,Balance\n02/01/2026,Deposit,,600000,600000\n"
               "01/03/2026,Cheque,200000,,400000\n05/03/2026,SMS charge,115,,399885\n")
        c, _s = ops.import_statement(self.bank, io.BytesIO(csv.encode()))
        self.assertEqual(c, 3)
        self.assertEqual(ops.auto_match(self.bank), 2)
        s = StatementLine.objects.get(matched_line__isnull=True)
        rec = ops.reconciliation(self.bank, date(2026, 3, 31))
        self.assertEqual(rec["difference"], 0)
        ops.post_statement_line(s, ledger.acct("bank_charges"), None)
        self.assertEqual(natural(self.bank.ledger), D("399885.00"))
        c, skipped = ops.import_statement(self.bank, io.BytesIO(csv.encode()))
        self.assertEqual((c, skipped), (0, 3))


class PeriodTests(TestCase):
    def setUp(self):
        ledger.ensure_chart()
        self.u, self.p = member("owner")

    def test_closed_month_rejects_manual_and_moves_automatic(self):
        FiscalPeriod.objects.create(year=2025, month=7, closed=True)
        with self.assertRaises(LedgerError):
            ledger.post(date=date(2025, 7, 10), memo="x", source="manual",
                        lines=[("office", 10, 0), ("bank_main", 0, 10)])
        e = ledger.post(date=date(2025, 7, 10), memo="late", source="payment",
                        lines=[("bank_main", 10, 0), ("other_income", 0, 10)])
        self.assertEqual(e.date, date(2025, 8, 1))
        self.assertIn("late posting", e.memo)

    def test_year_close_moves_result_to_retained(self):
        ledger.post(date=date(2025, 8, 1), memo="fee", source="payment",
                    lines=[("bank_main", 1000, 0), ("other_income", 0, 1000)])
        ledger.post(date=date(2025, 9, 1), memo="cost", source="expense",
                    lines=[("office", 300, 0), ("bank_main", 0, 300)])
        fy = date(2025, 7, 1)
        with self.assertRaises(LedgerError):
            ops.close_year(fy, None)
        for m in ops.fiscal_months(fy):
            FiscalPeriod.objects.create(year=m.year, month=m.month, closed=True)
        ops.close_year(fy, None)
        self.assertEqual(natural("retained"), D("700.00"))
        self.assertEqual(natural("other_income"), 0)
        st = reports.income_statement(fy, date(2026, 6, 30))  # report still shows the year's result
        self.assertEqual(st["net"], D("700.00"))
        self.assertTrue(reports.balance_sheet(date(2026, 7, 1))["balanced"])

    def test_reversal(self):
        e = ledger.post(date=timezone.localdate(), memo="oops", source="manual",
                        lines=[("office", 50, 0), ("bank_main", 0, 50)])
        ledger.reverse_entry(e, None, "typo")
        self.assertEqual(natural("office"), 0)
        with self.assertRaises(LedgerError):
            ledger.reverse_entry(JournalEntry.objects.get(pk=e.pk), None, "again")


class DeskTests(TestCase):
    def setUp(self):
        ledger.ensure_chart()
        from accounts.models import User
        self.fin = User.objects.create_user("f@x.com", "01900000001", "Pass@12345", full_name="Fin", is_staff=True)
        for code in ("view_finance", "post_journal", "close_period"):
            self.fin.user_permissions.add(Permission.objects.get(codename=code))
        self.other = User.objects.create_user("o@x.com", "01900000002", "Pass@12345", full_name="Other", is_staff=True)
        self.bank = BankAccount.objects.create(name="Ops", bank_name="DBBL", account_number="1", is_default=True)
        _u, p = member("owner")
        paid(p, "registration", D("3000"))

    def test_pages_open_for_finance_and_not_for_other_staff(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("accounting:dashboard")).status_code, 403)
        self.client.force_login(self.fin)
        for name in ("dashboard", "journal", "ledger", "trial_balance", "income_statement", "balance_sheet", "gateway",
                     "vat", "held", "bank", "record", "periods"):
            r = self.client.get(reverse(f"accounting:{name}"))
            self.assertEqual(r.status_code, 200, name)
        r = self.client.get(reverse("accounting:income_statement") + "?preset=month&format=csv")
        self.assertIn("GROSS INCOME", r.content.decode())
        self.assertEqual(self.client.get(reverse("accounting:reconcile", args=[self.bank.pk])).status_code, 200)

    def test_record_expense_and_journal(self):
        self.client.force_login(self.fin)
        r = self.client.post(reverse("accounting:record_kind", args=["expense"]), {
            "date": timezone.localdate(), "account": ledger.acct("office").pk, "bank": self.bank.pk, "amount": "1200",
            "payee": "Shop", "memo": "Paper"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(natural("office"), D("1200.00"))
        data = {"date": timezone.localdate(), "memo": "Move", "l-TOTAL_FORMS": "2", "l-INITIAL_FORMS": "0",
                "l-0-account": ledger.acct("salaries").pk, "l-0-debit": "100",
                "l-1-account": ledger.acct("office").pk, "l-1-credit": "90"}
        r = self.client.post(reverse("accounting:record_kind", args=["journal"]), data)
        self.assertEqual(r.status_code, 200)  # does not balance
        data["l-1-credit"] = "100"
        self.assertEqual(self.client.post(reverse("accounting:record_kind", args=["journal"]), data).status_code, 302)
        self.assertEqual(natural("salaries"), D("100.00"))
