from django.contrib import admin

from .models import (Account, BankAccount, BankDeduction, BankDeductionRule, FinanceSetting, FiscalPeriod,
                     GatewayChargeRate, GatewaySettlement, JournalEntry, JournalLine, RevenueSchedule, StatementLine)


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "type", "system_key", "is_active")
    list_filter = ("type", "is_active")
    search_fields = ("code", "name")

    def has_delete_permission(self, request, obj=None):
        return bool(obj and not obj.system_key and not obj.lines.exists()) if obj else False


@admin.register(FinanceSetting)
class FinanceSettingAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not FinanceSetting.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(GatewayChargeRate)
class GatewayChargeRateAdmin(admin.ModelAdmin):
    list_display = ("name", "keywords", "pct", "fixed", "effective_from", "is_default", "is_active")
    list_filter = ("is_active",)
    list_editable = ("is_active",)


class RuleInline(admin.TabularInline):
    model = BankDeductionRule
    extra = 0
    fields = ("name", "kind", "method", "amount", "pct", "base", "frequency", "month", "day", "vat_pct", "tax_pct", "is_active")
    show_change_link = True


@admin.register(BankAccount)
class BankAccountAdmin(admin.ModelAdmin):
    list_display = ("name", "bank_name", "branch", "account_number", "ledger", "is_default", "is_active")
    inlines = [RuleInline]


@admin.register(BankDeductionRule)
class BankDeductionRuleAdmin(admin.ModelAdmin):
    list_display = ("name", "bank", "kind", "method", "frequency", "base", "is_active")
    list_filter = ("bank", "kind", "frequency")


class LineInline(admin.TabularInline):
    model = JournalLine
    extra = 0
    can_delete = False
    readonly_fields = ("account", "debit", "credit", "party", "memo")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(JournalEntry)
class JournalEntryAdmin(admin.ModelAdmin):
    """Read only: entries are written by the finance desk and corrected by reversal."""
    list_display = ("number", "date", "memo", "source", "reference")
    list_filter = ("source",)
    search_fields = ("number", "memo", "reference", "source_key")
    date_hierarchy = "date"
    inlines = [LineInline]
    readonly_fields = [f.name for f in JournalEntry._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(FiscalPeriod, list_display=("__str__", "closed", "closed_by", "closed_at"))
admin.site.register(RevenueSchedule, list_display=("payment", "total", "recognized", "refunded", "start", "end"))
admin.site.register(GatewaySettlement, list_display=("date", "bank", "amount", "reference"))
admin.site.register(BankDeduction, list_display=("rule", "due_date", "base_amount", "amount", "vat_or_tax", "actual_total"))
admin.site.register(StatementLine, list_display=("bank", "date", "description", "amount", "matched_line", "ignored"))
