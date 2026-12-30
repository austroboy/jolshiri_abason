"""Base data for the live server: plans, sectors, document types, staff groups, chart of accounts.

No demo users, no demo passwords. Safe to run again; it only adds what is missing.
Create the first administrator afterwards with `manage.py createsuperuser`.
"""
from decimal import Decimal

from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import Sector, SiteSetting
from payments.models import GatewaySetting, Plan
from verification.models import DocumentType

from .seed_demo import PLANS, Command as Demo

GROUPS = {
    "Verification officer": ["verification.decide_verification", "verification.view_identity_documents",
                             "listings.review_property", "listings.view_private_location",
                             "bidding.review_tender", "messaging.review_message_reports",
                             "stays.review_stay", "stays.view_guest_register"],
    "Finance officer": ["stays.manage_payouts", "stays.approve_payouts", "accounting.view_finance",
                        "accounting.post_journal"],
    "Finance manager": ["accounting.view_finance", "accounting.post_journal", "accounting.close_period",
                        "stays.approve_payouts"],
    "Gate security": ["stays.view_guest_register"],
    "Listing reviewer": ["listings.review_property"],
}


class Command(BaseCommand):
    help = "Add the base data a live site needs (no demo users)."

    @transaction.atomic
    def handle(self, *args, **opts):
        SiteSetting.load()
        GatewaySetting.load()
        from accounting import demo as books
        from accounting.models import BankAccount
        new_bank = not BankAccount.objects.exists()
        books.setup()
        if new_bank:
            BankAccount.objects.filter(is_default=True).update(
                bank_name="Set the bank in the admin", branch="", account_number="0000")
        if not Plan.objects.exists():
            for i, (kind, name, desc, reg, ren, days, review, default) in enumerate(PLANS):
                Plan.objects.create(kind=kind, name=name, description=desc, registration_fee=Decimal(reg),
                                    renewal_fee=Decimal(ren), validity_days=days, requires_review=review,
                                    is_default=default, sort_order=i)
            self.stdout.write("Plans added (example prices: change them in the admin).")
        had_sectors = Sector.objects.exists()
        had_docs = DocumentType.objects.exists()
        from core.models import Plot
        had_plots = Plot.objects.exists()
        Demo().master_data()
        if not had_plots:
            Plot.objects.all().delete()  # sample plots are demo data; the Authority adds the real ones
        if not had_sectors:
            self.stdout.write("Sectors 1-18 added.")
        if not had_docs:
            self.stdout.write("Document types added.")
        for name, perms in GROUPS.items():
            g, _c = Group.objects.get_or_create(name=name)
            for code in perms:
                app, cod = code.split(".")
                g.permissions.add(Permission.objects.get(content_type__app_label=app, codename=cod))
        from core import guides
        guides.install()
        from operations import page_bn
        page_bn.install()
        from core import notice_bn
        notice_bn.install()
        from services import catalog
        n = catalog.install()
        if n:
            self.stdout.write(f"{n} service categories added.")
        self.stdout.write(self.style.SUCCESS("Base data ready. Next: manage.py createsuperuser"))
