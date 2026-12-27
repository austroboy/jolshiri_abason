from decimal import Decimal

from django import forms
from django.forms import formset_factory
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import Account, BankAccount


class Styled(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in self.fields.values():
            if not isinstance(f.widget, forms.CheckboxInput):
                f.widget.attrs.setdefault("class", "input")


def _dt():
    return forms.DateField(label=_("Date"), initial=timezone.localdate, widget=forms.DateInput(attrs={"type": "date"}))


def _money(label):
    return forms.DecimalField(label=label, min_value=Decimal("0.01"), max_digits=14, decimal_places=2)


class BankChoice(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.bank_name} · {obj.name} ({obj.masked})"


class ExpenseForm(Styled):
    date = _dt()
    account = forms.ModelChoiceField(label=_("Expense type"), queryset=Account.objects.filter(type="expense", is_active=True))
    bank = BankChoice(label=_("Paid from"), queryset=BankAccount.objects.filter(is_active=True), empty_label=None)
    amount = _money(_("Amount (BDT)"))
    payee = forms.CharField(label=_("Paid to"), max_length=100)
    reference = forms.CharField(label=_("Voucher or cheque number"), max_length=80, required=False)
    memo = forms.CharField(label=_("What for"), max_length=200)


class SettlementForm(Styled):
    date = _dt()
    bank = BankChoice(label=_("Received in"), queryset=BankAccount.objects.filter(is_active=True), empty_label=None)
    amount = _money(_("Amount credited by SSLCommerz (BDT)"))
    reference = forms.CharField(label=_("Settlement reference"), max_length=80)
    note = forms.CharField(label=_("Note"), max_length=200, required=False)


class VatDepositForm(Styled):
    date = _dt()
    bank = BankChoice(label=_("Paid from"), queryset=BankAccount.objects.filter(is_active=True), empty_label=None)
    amount = _money(_("VAT deposited (BDT)"))
    reference = forms.CharField(label=_("Treasury challan number"), max_length=80)
    period = forms.CharField(label=_("For tax period"), max_length=40, help_text=_("For example: November 2026"))


class JournalHeadForm(Styled):
    date = _dt()
    memo = forms.CharField(label=_("Description"), max_length=200)
    reference = forms.CharField(label=_("Reference"), max_length=80, required=False)


class JournalLineForm(Styled):
    account = forms.ModelChoiceField(label=_("Account"), queryset=Account.objects.filter(is_active=True), required=False)
    debit = forms.DecimalField(label=_("Debit"), min_value=0, max_digits=14, decimal_places=2, required=False)
    credit = forms.DecimalField(label=_("Credit"), min_value=0, max_digits=14, decimal_places=2, required=False)
    memo = forms.CharField(label=_("Line note"), max_length=200, required=False)


JournalLineFormSet = formset_factory(JournalLineForm, extra=4, max_num=12)


class StatementImportForm(Styled):
    file = forms.FileField(label=_("Bank statement (CSV)"),
                           help_text=_("Columns: date, description, amount (or debit and credit), reference, balance. "
                                       "Dates as 2026-12-31 or 31/12/2026."))


class PostStatementLineForm(Styled):
    account = forms.ModelChoiceField(label=_("Record as"), queryset=Account.objects.filter(is_active=True,
                                                                                         type__in=["expense", "income", "liability", "asset"]))
