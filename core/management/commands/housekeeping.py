"""Run every scheduled job once. Schedule this every 15 minutes on the server (see DEPLOY.md)."""
from io import StringIO

from django.core.management import call_command
from django.core.management.base import BaseCommand

JOBS = ["process_memberships", "listing_housekeeping", "tender_housekeeping", "stay_housekeeping",
        "service_housekeeping", "accounting_housekeeping", "operations_housekeeping", "assistant_housekeeping"]


class Command(BaseCommand):
    help = "Run all housekeeping jobs: renewals, listings, tenders, stays, services, accounts and support."

    def handle(self, *args, **opts):
        failed = 0
        for job in JOBS:
            out = StringIO()
            try:
                call_command(job, stdout=out)
                line = out.getvalue().strip().splitlines()[-1:] or ["done"]
                self.stdout.write(f"{job}: {line[0]}")
            except Exception as exc:  # noqa: BLE001 - one failing job must not stop the others
                failed += 1
                self.stderr.write(f"{job}: FAILED {exc}")
        if failed:
            raise SystemExit(1)
