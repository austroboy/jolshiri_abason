from django.core.management.base import BaseCommand

from accounting import rules


class Command(BaseCommand):
    help = "Post anything missed, earn membership fees to date, and apply bank deductions that are due. Run hourly."

    def handle(self, *args, **opts):
        n = rules.backfill()
        r = rules.recognize_revenue()
        cfg = rules.FinanceSetting.load()
        b = rules.apply_due_deductions() if cfg.auto_bank_deductions else 0
        self.stdout.write(f"Caught up: {n}; income entries: {r}; bank deductions: {b}")
