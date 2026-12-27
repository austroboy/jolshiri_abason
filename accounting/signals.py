from django.db.models.signals import post_save
from django.dispatch import receiver

from payments.models import Payment, Refund
from stays.models import Booking, HostPenalty, Payout

from . import rules


@receiver(post_save, sender=Payment)
def on_payment(sender, instance, raw=False, **kwargs):
    if not raw and instance.status in rules.PAID_STATES:
        rules.safe(rules.post_payment, instance)


@receiver(post_save, sender=Refund)
def on_refund(sender, instance, raw=False, **kwargs):
    if not raw and instance.status == Refund.Status.COMPLETED:
        rules.safe(rules.post_refund, instance)


@receiver(post_save, sender=Booking)
def on_booking(sender, instance, raw=False, **kwargs):
    if not raw and instance.payment_id and instance.released_at:
        rules.safe(rules.sync_booking, instance)


@receiver(post_save, sender=Payout)
def on_payout(sender, instance, raw=False, **kwargs):
    if not raw and instance.status == "paid":
        rules.safe(rules.post_payout, instance)


@receiver(post_save, sender=HostPenalty)
def on_penalty(sender, instance, created, raw=False, **kwargs):
    if not raw and created:
        rules.safe(rules.post_penalty, instance)
