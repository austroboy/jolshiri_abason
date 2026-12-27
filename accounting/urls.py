from django.urls import path

from . import views

app_name = "accounting"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("journal/", views.journal, name="journal"),
    path("journal/<int:pk>/", views.entry, name="entry"),
    path("ledger/", views.account_ledger, name="ledger"),
    path("trial-balance/", views.trial_balance, name="trial_balance"),
    path("income-statement/", views.income_statement, name="income_statement"),
    path("balance-sheet/", views.balance_sheet, name="balance_sheet"),
    path("sslcommerz/", views.gateway, name="gateway"),
    path("vat/", views.vat, name="vat"),
    path("money-held/", views.held, name="held"),
    path("bank/", views.bank, name="bank"),
    path("bank/<int:pk>/reconcile/", views.reconcile, name="reconcile"),
    path("record/", views.record, name="record"),
    path("record/<slug:kind>/", views.record, name="record_kind"),
    path("periods/", views.periods, name="periods"),
]
