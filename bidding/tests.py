from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from bidding import services
from bidding.models import Bid, Project, SiteVisit, Tender
from core.models import Sector
from listings.models import Property

User = get_user_model()
N = [0]


def member(kind, company=""):
    N[0] += 1
    u = User.objects.create_user(f"u{N[0]}@x.com", f"0181111{N[0]:04d}", "Pass@12345", full_name=f"User {N[0]}",
                                 email_verified=True, mobile_verified=True)
    p = Profile.objects.create(user=u, kind=kind, display_name=u.full_name, company_name=company,
                               status="active", is_verified=True, valid_until=timezone.now() + timedelta(days=60))
    return u, p


class BiddingTests(TestCase):
    def setUp(self):
        self.sector = Sector.objects.create(name="Sector 12", order=12)
        self.ou, self.owner = member("owner")
        self.d1u, self.d1 = member("developer", "Alpha Builders")
        self.d2u, self.d2 = member("developer", "Beta Homes")
        self.plot = Property.objects.create(owner=self.owner, kind="plot", title="Plot", sector=self.sector, road="5",
                                            plot_no="6", size_katha=5, status="published", published_at=timezone.now(),
                                            for_developer=True)
        self.t = Tender.objects.create(owner=self.owner, property=self.plot, kind="development", title="JV tender",
                                       scope="Build", closes_at=timezone.now() + timedelta(days=5))
        services.publish(self.t)

    def as_(self, user, profile):
        self.client.force_login(user)
        s = self.client.session
        s["active_profile_id"] = profile.pk
        s.save()

    def bid(self, user, profile, share="50", **extra):
        self.as_(user, profile)
        data = {"form": "bid", "arrangement": "jv", "owner_share_pct": share, "handover_months": "30"}
        data.update(extra)
        return self.client.post(reverse("bidding:tender", args=[self.t.pk]), data)

    def close(self):
        Tender.objects.filter(pk=self.t.pk).update(closes_at=timezone.now() - timedelta(minutes=1))
        self.t.refresh_from_db()

    def test_tender_opens_for_published_plot(self):
        self.assertEqual(self.t.status, Tender.Status.OPEN)

    def test_sealed_from_other_bidders(self):
        self.bid(self.d1u, self.d1, "47.5")
        r = self.bid(self.d2u, self.d2, "52")
        r = self.client.get(reverse("bidding:tender", args=[self.t.pk]))
        self.assertNotContains(r, "47.5")
        self.assertNotContains(r, "Alpha Builders")

    def test_owner_cannot_see_prices_before_close(self):
        self.bid(self.d1u, self.d1, "47.5")
        self.as_(self.ou, self.owner)
        r = self.client.get(reverse("bidding:tender", args=[self.t.pk]))
        self.assertNotContains(r, "47.5")
        self.close()
        r = self.client.get(reverse("bidding:tender", args=[self.t.pk]))
        self.assertContains(r, "47.5")

    def test_late_bid_refused(self):
        self.close()
        self.bid(self.d1u, self.d1)
        self.assertFalse(Bid.objects.exists())

    def test_revision_kept(self):
        self.bid(self.d1u, self.d1, "45")
        self.bid(self.d1u, self.d1, "50")
        b = Bid.objects.get()
        self.assertEqual(b.version, 2)
        self.assertEqual(b.revisions.get().data["owner_share_pct"], "45.00")

    def test_unpaid_developer_cannot_bid(self):
        self.d1.status = "payment_pending"
        self.d1.save()
        self.bid(self.d1u, self.d1)
        self.assertFalse(Bid.objects.exists())

    def test_invite_only(self):
        self.t.invite_only = True
        self.t.save()
        self.t.invited.add(self.d2)
        self.as_(self.d1u, self.d1)
        self.assertEqual(self.client.get(reverse("bidding:tender", args=[self.t.pk])).status_code, 404)

    def test_final_round_only_shortlisted(self):
        self.bid(self.d1u, self.d1, "45")
        self.bid(self.d2u, self.d2, "50")
        self.close()
        b1 = Bid.objects.get(developer=self.d1)
        services.shortlist(self.t, [b1.pk])
        services.start_final_round(self.t, 24)
        self.bid(self.d2u, self.d2, "60")
        self.assertEqual(Bid.objects.get(developer=self.d2).owner_share_pct, Decimal("50"))
        self.bid(self.d1u, self.d1, "52")
        b1.refresh_from_db()
        self.assertEqual(b1.owner_share_pct, Decimal("52"))
        self.assertTrue(b1.is_final_offer)

    def test_award_creates_project_and_hides_price_from_losers(self):
        self.bid(self.d1u, self.d1, "47.5")
        self.bid(self.d2u, self.d2, "50")
        self.close()
        mail.outbox.clear()
        self.as_(self.ou, self.owner)
        b2 = Bid.objects.get(developer=self.d2)
        self.client.post(reverse("bidding:action", args=[self.t.pk]), {"action": "award", "bid": b2.pk})
        pr = Project.objects.get()
        self.assertEqual(pr.developer, self.d2)
        self.assertTrue(pr.milestones.exists())
        self.assertEqual(Bid.objects.get(developer=self.d1).status, "not_selected")
        loser_mail = [m for m in mail.outbox if self.d1u.email in m.to][0]
        self.assertNotIn("50", loser_mail.body)

    def test_cannot_award_while_open(self):
        self.bid(self.d1u, self.d1)
        with self.assertRaises(services.BidError):
            services.award(self.t, Bid.objects.get())

    def test_project_milestone_flow(self):
        self.bid(self.d1u, self.d1)
        self.close()
        pr = services.award(self.t, Bid.objects.get())
        m = pr.milestones.first()
        self.as_(self.d1u, self.d1)
        self.client.post(reverse("bidding:project", args=[pr.pk]), {"form": "progress", "milestone": m.pk, "text": "Done"})
        m.refresh_from_db()
        self.assertEqual(m.status, "submitted")
        self.as_(self.ou, self.owner)
        self.client.post(reverse("bidding:project", args=[pr.pk]), {"form": "milestone_decision", "milestone": m.pk,
                                                                     "decision": "accept"})
        m.refresh_from_db()
        self.assertEqual(m.status, "accepted")
        self.assertGreater(pr.progress, 0)
        other_u, other = member("owner")
        self.as_(other_u, other)
        self.assertEqual(self.client.get(reverse("bidding:project", args=[pr.pk])).status_code, 404)

    def test_site_visit(self):
        vu, v = member("visitor")
        self.as_(vu, v)
        when = (timezone.localtime() + timedelta(days=2)).replace(hour=11, minute=0)
        self.client.post(reverse("bidding:visit_request", args=[self.plot.pk]),
                         {"when": when.strftime("%Y-%m-%dT%H:%M"), "people": 2})
        visit = SiteVisit.objects.get()
        self.as_(self.ou, self.owner)
        self.client.post(reverse("bidding:visit_action", args=[visit.pk]), {"action": "accept", "representative": "Caretaker"})
        visit.refresh_from_db()
        self.assertEqual(visit.status, "accepted")
