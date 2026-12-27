"""Demo content for Part 9: staff roles, pages, help, cases, reports and gate passes."""
from datetime import datetime, time, timedelta

from django.contrib.auth.models import Group, Permission
from django.utils import timezone

from accounts.models import Profile, User

from . import logic
from .models import FAQ, ContentReport, GateLog, GatePass, Page, Ticket

GROUPS = {
    "Support agent": ["operations.handle_ticket", "operations.moderate_content", "operations.view_ops_dashboard"],
    "Dispute officer": ["operations.decide_dispute", "operations.handle_ticket", "operations.view_ops_dashboard"],
    "Content editor": ["operations.edit_content"],
    "Gate security": ["operations.check_gate_pass", "stays.view_guest_register"],
    "Auditor": ["operations.view_audit", "operations.view_ops_dashboard", "accounting.view_finance"],
    "Verification officer": ["operations.view_ops_dashboard"],
}
STAFF = [("support@jolshiri.local", "01766666666", "Support@12345", "Tania Rahman (Support)",
          ["Support agent", "Dispute officer", "Content editor"]),
         ("gate@jolshiri.local", "01777777777", "Gate@12345", "Gate 1 Security", ["Gate security"])]

PAGES = [
    ("about", "About Jolshiri Abashon", "The official online platform of the Jolshiri Abashon housing project.", True, 1, """
Jolshiri Abashon is a planned residential area beside Purbachal, developed under the Bangladesh Army. This platform is
the single place for residents, buyers, developers, service shops and guests to work with each other and with the Authority.

## What you can do here
- Owners post plots, buildings and flats after their ownership is checked.
- Visitors search properties, compare them and book site visits.
- Developers bid on plot development and interior work through open, sealed tenders.
- Residents book trusted home services and make gate passes for their guests.
- Approved owners host short stays in the sectors where the Authority allows it.

## Who runs it
The platform is operated for the Jolshiri Abashon Authority. Every account is verified before it can publish or bid, and
every payment goes through SSLCommerz with a receipt.
"""),
    ("how-it-works", "How it works", "From registration to your first deal, step by step.", True, 2, """
## 1. Register
Create one login with your e-mail and mobile number. You can then open one account of each type: owner, visitor,
developer or service provider.

## 2. Pay and verify
Pay the registration fee for the account type through SSLCommerz. Upload the documents asked for; an officer checks them,
usually within two working days.

## 3. Use the platform
- **Owners** post property, invite developers, host stays and request home services.
- **Visitors** search, save, compare and book site visits.
- **Developers** bid on tenders and manage awarded projects with milestones.
- **Service shops** answer requests with quotations and finish jobs with a completion code.

## 4. Renew
Your registration is valid for the period shown at payment. We remind you before it ends; renew early and the new period
starts when the current one ends.
"""),
    ("terms", "Terms of use", "The rules every member agrees to.", True, 3, """
## Accounts
One person may hold one account of each type under one e-mail. Information you give must be true and kept up to date.
Registration fees are valid for the period shown at payment.

## Listings and tenders
Only the verified owner, or a person authorised in writing, may post a property. Transfer of any plot is subject to the
Authority's approval. Bids are binding for the validity period stated in the tender.

## Payments and refunds
Payments are processed by SSLCommerz. Refunds follow the policy shown before payment and go back to the original payment
method. Gateway charges may not be refundable.

## Conduct
Do not post false information, phone numbers or links in public text, or photographs of security installations. The
Authority may hide content or suspend accounts that break these rules.

## Disputes
Members first try to settle a disagreement in the dispute centre. A dispute officer's decision on refunds through the
platform is final for the platform; it does not limit any right under the law of Bangladesh.
"""),
    ("privacy", "Privacy policy", "What we keep, why, and who can see it.", True, 4, """
## What we keep
Your name, e-mail, mobile number, the documents you upload for verification, your listings, bookings, payments and
messages.

## Who can see it
- Other members see only your display name and public listing details. Exact addresses are shown only after a booking or
  an accepted job.
- Verification officers see your documents. Every time a document is opened it is recorded.
- Gate security sees the names on gate passes and the guest register for short stays.

## Messages
Messages are stored encrypted. Staff can read a conversation only when one of its members reports it.

## Your choices
You can change notification settings, download your receipts and close an account type at any time. Some records must be
kept for accounting and legal reasons.
"""),
    ("refund-policy", "Refund policy", "When fees are refunded and how long it takes.", True, 5, """
## Registration fees
If your documents are rejected, the fee is refunded as set by the Authority for that plan, usually less the gateway charge.
Fees are not refunded after the account has been approved.

## Service request fees
Refunded in full if no shop answers in time.

## Short stays
Follow the cancellation policy shown on the stay: flexible, moderate or strict. The security deposit is returned
automatically if the host makes no damage claim within the set days.

## How long it takes
Refunds go back to the card, bank or wallet you paid with, normally within 7 to 10 working days of approval.
"""),
    ("stay-rules", "Short-stay rules", "For hosts and guests in permitted sectors.", True, 6, """
- Short stays are allowed only in sectors the Authority permits.
- The names and ID of all adult guests must be entered before arrival.
- Quiet hours are from 11 pm to 7 am.
- No events or parties without written permission.
- Guests enter with the gate pass made for the booking.
"""),
]

FAQS = [
    ("How much is the registration fee?", "The fee depends on the account type and plan. You will see the current fees on the Fees page before you pay. The Authority sets them and may change them for future payments.", "all"),
    ("Can I have an owner and a visitor account with one e-mail?", "Yes. One e-mail can hold one account of each type: owner, visitor, developer and service provider. Switch between them from the menu at the top.", "all"),
    ("How long does verification take?", "Usually two working days after you upload all required documents. You get a notification when it is done or if more documents are needed.", "all"),
    ("What happens when my registration ends?", "You get reminders before the end date. After it ends there is a short grace period; after that your listings are hidden and messaging stops until you renew.", "all"),
    ("How do I get a refund?", "Refunds are made automatically where the rules allow it, for example when no shop answers a service request. For anything else, open a support request or a dispute and attach the details.", "all"),
    ("How do I make a gate pass for a guest?", "Open Gate passes from the menu, enter the guest's name and date, and send them the link. The guard scans the QR code at the gate and you are told when they arrive.", "owner"),
    ("Why can't my flat be listed as a short stay?", "Short stays are allowed only in sectors the Authority permits. If your sector is not open, the option will not appear.", "owner"),
    ("How do sealed bids work?", "Bid amounts are hidden from everyone until the closing time. After the tender closes, the owner sees all bids together and may ask the top bidders for a final offer.", "developer"),
    ("When do I pay the shop for a job?", "The request fee is paid on the platform. The job price is agreed in the quotation and paid to the shop directly after the work, when you give the completion code.", "owner"),
    ("How do I get more service requests?", "Keep your services and guide prices up to date, answer quickly, and finish jobs well. Shops with good ratings are shown first.", "service"),
    ("Is my exact address shown to everyone?", "No. Public listings show only the sector. The exact address is shared only with a confirmed guest or the shop you choose.", "all"),
    ("What can I do if a host or shop does not keep their word?", "Raise a dispute from the booking or job page. The other side can answer, and a dispute officer decides. A refund, if any, goes back to your original payment.", "all"),
]


def setup_staff(stdout=None):
    for name, perms in GROUPS.items():
        g, _c = Group.objects.get_or_create(name=name)
        for code in perms:
            app, cod = code.split(".")
            g.permissions.add(Permission.objects.get(content_type__app_label=app, codename=cod))
    for email, mobile, pw, full, groups in STAFF:
        if not User.objects.filter(email=email).exists():
            u = User.objects.create_user(email, mobile, pw, full_name=full, is_staff=True, email_verified=True,
                                         mobile_verified=True)
            u.groups.add(*Group.objects.filter(name__in=groups))
            if stdout:
                stdout.write(f"Staff created: {email} / {pw}")


def content(admin):
    for slug, title, summary, foot, order, body in PAGES:
        Page.objects.get_or_create(slug=slug, defaults={"title": title, "summary": summary, "body": body.strip(),
                                                         "in_footer": slug in ("refund-policy", "stay-rules"),
                                                         "order": order, "updated_by": admin})
    if not FAQ.objects.exists():
        for i, (q, a, aud) in enumerate(FAQS):
            FAQ.objects.create(question=q, answer=a, audience=aud, order=i)


def cases():
    if Ticket.objects.exists():
        return
    support = User.objects.get(email="support@jolshiri.local")
    owner = Profile.objects.get(user__email="owner@demo.local", kind="owner")
    visitor = Profile.objects.get(user__email="visitor@demo.local", kind="visitor")
    dev = Profile.objects.filter(user__email="developer@demo.local").first()
    t1 = logic.open_ticket(owner, kind="support", category="payment", subject="Renewal receipt shows the old address",
                           body="My renewal receipt still shows my old flat number. Can the receipt be corrected?")
    logic.reply(t1, support, "Thank you. Receipts use the address in your profile at the time of payment. Please update the "
                "address in Settings and we will issue a corrected copy.")
    logic.reply(t1, owner.user, "Done, I have updated it now.")
    t2 = logic.open_ticket(visitor, kind="support", category="account", subject="How do I add my son as a co-viewer?",
                           body="Can my son use my visitor account to look at properties when I am abroad?", priority="low")
    logic.reply(t2, support, "Each person needs their own login, but he can register a visitor account with his own "
                "e-mail. Accounts cannot be shared.")
    logic.resolve(t2, support, "Explained that each person registers separately; accounts are personal.")
    logic.close(t2, visitor.user, 5)
    if dev:
        logic.open_ticket(dev, kind="support", category="tender", subject="Cannot upload a 25 MB drawing to my bid",
                          body="Our architectural drawing is 25 MB. The upload stops. What is the limit?", priority="high")
    items = logic.disputable(visitor)
    from stays.models import Booking
    done = Booking.objects.filter(guest=visitor, status="completed").first()
    stay = f"stays.booking:{done.pk}" if done else next((k for k, *_r in items if k.startswith("stays.booking")), None)
    if stay:
        d = logic.open_ticket(visitor, kind="dispute", category="stay", subject="Air conditioner did not work for two nights",
                              body="The bedroom air conditioner was broken for both nights. The host said a technician would "
                              "come but nobody came. I ask for one night back.", related_key=stay, amount=6000)
        logic.reply(d, owner.user, "The technician came on the second day but the part was not available. I offered a fan "
                    "and a discount on a future stay.")
        logic.reply(d, support, "Thank you both. We are checking the service record for the flat and will decide within "
                    "two days.", internal=False)
        logic.reply(d, support, "Service shop record shows the visit on day 2. Suggest partial refund of one night.",
                    internal=True)
    Ticket.objects.filter(pk=t1.pk).update(created_at=timezone.now() - timedelta(days=3),
                                           due_at=timezone.now() - timedelta(hours=5))


def reports():
    if ContentReport.objects.exists():
        return
    from listings.models import Property
    from services.models import ServiceReview
    visitor = Profile.objects.get(user__email="visitor@demo.local", kind="visitor")
    dev = Profile.objects.filter(user__email="developer2@demo.local").first()
    owner = Profile.objects.get(user__email="owner@demo.local", kind="owner")
    p = Property.objects.exclude(owner=visitor).filter(status="published").exclude(owner__user=visitor.user).first()
    if p:
        logic.report(visitor, "listings.property", p.pk, "contact", "The description has a phone number in it.")
        if dev:
            logic.report(dev, "listings.property", p.pk, "false", "The plot size looks larger than the allotment record.")
    r = ServiceReview.objects.first()
    if r and dev:
        logic.report(dev, "services.servicereview", r.pk, "offensive", "")
    if owner and dev and owner.user_id != dev.user_id:
        pass


def gate():
    if GatePass.objects.filter(kind__in=["visitor", "worker", "delivery"]).exists():
        return
    owner = Profile.objects.get(user__email="owner@demo.local", kind="owner")
    guard = User.objects.get(email="gate@jolshiri.local")
    today = timezone.localdate()

    def at(d, h):
        return timezone.make_aware(datetime.combine(d, time(h, 0)))

    g1 = GatePass.objects.create(host=owner, kind="visitor", guest_name="Shafiqul Alam", guest_mobile="01811223344", persons=3,
                                 vehicle_no="Dhaka Metro GA 11-2345", purpose="Family visit",
                                 destination="Sector 7, Road 3, Plot 10", valid_from=at(today, 6), valid_until=at(today, 23))
    GatePass.objects.create(host=owner, kind="worker", guest_name="Babul Mia (painter)", guest_mobile="01911002200",
                            purpose="Painting the balcony", destination="Sector 7, Road 3, Plot 10",
                            valid_from=at(today + timedelta(days=1), 6), valid_until=at(today + timedelta(days=3), 23),
                            multi_entry=True)
    GatePass.objects.create(host=owner, kind="delivery", guest_name="Furniture delivery (Otobi)", vehicle_no="Dhaka Metro NA 14-5678",
                            purpose="Sofa delivery", destination="Sector 7, Road 3, Plot 10",
                            valid_from=at(today - timedelta(days=4), 6), valid_until=at(today - timedelta(days=4), 23))
    GateLog.objects.create(gate_pass=g1, code_entered=g1.code, direction="in", allowed=True, reason="Valid", gate="Gate 1",
                           guard=guard, at=timezone.now() - timedelta(hours=1))
    GateLog.objects.create(code_entered="ZZ99XX11", direction="in", allowed=False, reason="Unknown code", gate="Gate 1",
                           guard=guard, at=timezone.now() - timedelta(hours=2))


def run(admin, stdout=None):
    setup_staff(stdout)
    content(admin)
    cases()
    reports()
    gate()
