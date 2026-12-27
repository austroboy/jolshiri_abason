from datetime import timedelta

from django.db import transaction
from django.forms.models import model_to_dict
from django.urls import reverse
from django.utils import timezone

from core.notify import notify
from listings.models import Property

from .models import Bid, BidRevision, DeveloperInfo, Milestone, Project, Tender

DEFAULT_MILESTONES = {
    "development": ["Agreement signed and plan approved", "Piling and foundation", "Structure complete",
                    "Brick, plumbing and electrical work", "Finishing", "Handover"],
    "interior": ["Design approved", "Materials delivered", "Civil and electrical changes", "Installation and finishing",
                 "Handover"],
}


class BidError(Exception):
    pass


def eligible_properties(owner, kind):
    qs = owner.properties.exclude(status__in=[Property.Status.SOLD, Property.Status.REJECTED])
    if kind == Tender.Kind.DEVELOPMENT:
        return qs.filter(kind=Property.Kind.PLOT)
    return qs.filter(kind__in=[Property.Kind.BUILDING, Property.Kind.FLAT],
                     completion__in=[Property.Completion.COMPLETE, Property.Completion.SEMI])


def does(profile, kind):
    info = DeveloperInfo.objects.filter(profile=profile).first()
    if not info:
        return kind == Tender.Kind.DEVELOPMENT
    return info.does_interior if kind == Tender.Kind.INTERIOR else info.does_construction


def open_tenders_for(profile):
    qs = Tender.objects.filter(status=Tender.Status.OPEN, closes_at__gt=timezone.now())
    kinds = [k for k in Tender.Kind.values if does(profile, k)]
    from django.db.models import Q
    return qs.filter(kind__in=kinds).filter(Q(invite_only=False) | Q(invited=profile)).distinct()


@transaction.atomic
def publish(tender):
    """Open at once when the property has already been reviewed; otherwise staff review first."""
    if tender.property.status == Property.Status.PUBLISHED and tender.owner.is_verified:
        tender.status = Tender.Status.OPEN
        tender.opens_at = timezone.now()
    else:
        tender.status = Tender.Status.IN_REVIEW
    tender.save()
    if tender.status == Tender.Status.OPEN:
        transaction.on_commit(lambda: announce(tender))
    return tender


def approve(tender, officer):
    tender.status = Tender.Status.OPEN
    tender.opens_at = timezone.now()
    tender.review_note = f"Approved by {officer.full_name}"
    tender.save()
    announce(tender)


def announce(tender):
    from accounts.models import Profile
    url = reverse("bidding:tender", args=[tender.pk])
    if tender.invite_only:
        targets = tender.invited.all()
    else:
        targets = Profile.objects.filter(kind="developer", status="active", is_verified=True)
    for dev in targets:
        if does(dev, tender.kind):
            notify(dev, "New tender open for bids",
                   f'"{tender.title}" in {tender.property.sector} is open until '
                   f"{timezone.localtime(tender.closes_at):%d %b %Y, %I:%M %p}.", url)


def can_bid(tender, dev):
    tender.refresh_state()
    if dev.kind != "developer":
        raise BidError("Only developer companies can bid.")
    if not dev.is_paid_active or not dev.is_verified:
        raise BidError("Your company registration must be paid and verified before you can bid.")
    if not does(dev, tender.kind):
        raise BidError("Your company profile does not include this type of work. Update it under Portfolio.")
    if tender.invite_only and not tender.invited.filter(pk=dev.pk).exists():
        raise BidError("This tender is for invited companies only.")
    if tender.owner.user_id == dev.user_id:
        raise BidError("You cannot bid on your own tender.")
    final_round = tender.status == Tender.Status.BAFO
    if final_round:
        bid = tender.bids.filter(developer=dev, status=Bid.Status.SHORTLISTED).first()
        if not bid:
            raise BidError("Only shortlisted companies can send a final offer.")
        if timezone.now() >= tender.bafo_deadline:
            raise BidError("The time for final offers has passed.")
        return True
    if not tender.is_open:
        # SRS BID-05: late bids are refused by server time.
        raise BidError("This tender is closed. Bids are no longer accepted.")
    return True


def _snapshot(bid):
    data = model_to_dict(bid, exclude=["attachment", "tender", "developer"])
    return {k: (str(v) if v is not None else None) for k, v in data.items()}


@transaction.atomic
def save_bid(tender, dev, form):
    """Create or revise the company's bid. Earlier versions are kept."""
    tender = Tender.objects.select_for_update().get(pk=tender.pk)
    can_bid(tender, dev)
    existing = Bid.objects.filter(tender=tender, developer=dev).first()
    bid = form.save(commit=False)
    if existing:
        BidRevision.objects.create(bid=existing, version=existing.version, data=_snapshot(existing))
        bid.pk, bid.version, bid.created_at = existing.pk, existing.version + 1, existing.created_at
        if not form.cleaned_data.get("attachment") and existing.attachment:
            bid.attachment = existing.attachment
        bid.status = Bid.Status.SHORTLISTED if tender.status == Tender.Status.BAFO else Bid.Status.SUBMITTED
    bid.tender, bid.developer = tender, dev
    bid.is_final_offer = tender.status == Tender.Status.BAFO
    bid.submitted_at = timezone.now()
    bid.save()
    return bid


def withdraw(bid):
    if not bid.tender.is_open:
        raise BidError("A bid can be withdrawn only while the tender is open.")
    BidRevision.objects.create(bid=bid, version=bid.version, data=_snapshot(bid))
    bid.status = Bid.Status.WITHDRAWN
    bid.save(update_fields=["status"])


def shortlist(tender, bid_ids):
    tender.refresh_state()
    if tender.status not in (Tender.Status.CLOSED, Tender.Status.BAFO):
        raise BidError("You can shortlist after the tender closes.")
    tender.live_bids().filter(pk__in=bid_ids).update(status=Bid.Status.SHORTLISTED)
    tender.live_bids().exclude(pk__in=bid_ids).filter(status=Bid.Status.SHORTLISTED).update(status=Bid.Status.SUBMITTED)


def start_final_round(tender, hours):
    if tender.status != Tender.Status.CLOSED:
        raise BidError("A final round can start only after closing.")
    shortlisted = tender.bids.filter(status=Bid.Status.SHORTLISTED)
    if not shortlisted.exists():
        raise BidError("Shortlist at least one company first.")
    tender.status = Tender.Status.BAFO
    tender.bafo_deadline = timezone.now() + timedelta(hours=hours)
    tender.save()
    for b in shortlisted:
        notify(b.developer, "You are shortlisted: send your final offer",
               f'You are shortlisted for "{tender.title}". Send your best and final offer before '
               f"{timezone.localtime(tender.bafo_deadline):%d %b, %I:%M %p}.", reverse("bidding:tender", args=[tender.pk]))


@transaction.atomic
def award(tender, bid):
    tender = Tender.objects.select_for_update().get(pk=tender.pk)
    tender.refresh_state(save=False)
    if tender.status not in (Tender.Status.CLOSED, Tender.Status.BAFO):
        raise BidError("A tender can be awarded after it closes.")
    if bid.tender_id != tender.pk or bid.status == Bid.Status.WITHDRAWN:
        raise BidError("This bid cannot be awarded.")
    bid.status = Bid.Status.AWARDED
    bid.save(update_fields=["status"])
    losers = list(tender.live_bids().exclude(pk=bid.pk))
    tender.live_bids().exclude(pk=bid.pk).update(status=Bid.Status.NOT_SELECTED)
    tender.status, tender.awarded_bid, tender.awarded_at = Tender.Status.AWARDED, bid, timezone.now()
    tender.save()
    months = bid.duration_months or bid.handover_months or 6
    project = Project.objects.create(
        tender=tender, bid=bid, owner=tender.owner, developer=bid.developer, title=tender.title,
        start_date=timezone.localdate(), planned_finish=timezone.localdate() + timedelta(days=30 * months))
    names = DEFAULT_MILESTONES[tender.kind]
    stages = [s.strip() for s in (bid.payment_stages or "").splitlines() if s.strip()]
    step = max(1, (30 * months) // len(names))
    for i, title in enumerate(names):
        Milestone.objects.create(project=project, title=title, order=i,
                                 due_date=timezone.localdate() + timedelta(days=step * (i + 1)),
                                 payment_due=stages[i] if i < len(stages) else "")
    url = reverse("bidding:project", args=[project.pk])
    notify(bid.developer, "Your bid has been accepted", f'Congratulations. Your bid for "{tender.title}" was accepted. '
           "The project page is open for the agreement and milestones.", url)
    for b in losers:
        # SRS BID-12: the winning price is not revealed.
        notify(b.developer, "Tender result", f'Thank you for bidding on "{tender.title}". Another offer was chosen this time.')
    return project


def cancel(tender, reason):
    if tender.status in (Tender.Status.AWARDED, Tender.Status.CANCELLED):
        raise BidError("This tender cannot be cancelled.")
    tender.status, tender.cancel_reason = Tender.Status.CANCELLED, reason
    tender.save()
    for b in tender.live_bids():
        notify(b.developer, "Tender cancelled", f'"{tender.title}" was cancelled by the owner. Reason: {reason}')
