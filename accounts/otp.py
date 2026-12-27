"""Sending one-time codes. SMS goes to the log until a gateway is connected."""
import logging

from django.conf import settings
from django.contrib import messages
from django.core.mail import send_mail
from django.utils.translation import gettext as _

from .models import OTPCode

log = logging.getLogger("accounts.otp")


def send_sms(mobile, text):
    # Replace with the SMS gateway client when the account is ready.
    log.info("SMS to %s: %s", mobile, text)


def send_code(request, user, purpose):
    code = OTPCode.issue(user, purpose)
    text = _("Your Jolshiri Abashon code is %(code)s. It expires in %(m)s minutes.") % {
        "code": code, "m": settings.OTP_TTL_MINUTES}
    if purpose == OTPCode.Purpose.MOBILE:
        send_sms(user.mobile, text)
        target = user.mobile
    else:
        send_mail(_("Your verification code"), text, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
        target = user.email
    if settings.OTP_SHOW_ON_SCREEN:
        messages.info(request, _("Development mode: code for %(t)s is %(c)s") % {"t": target, "c": code})
    return code
