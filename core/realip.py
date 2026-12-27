"""Behind nginx on a unix socket REMOTE_ADDR is empty. nginx passes the visitor's address
(Cloudflare's CF-Connecting-IP) as X-Real-IP; use it when TRUST_X_REAL_IP is on."""
from django.conf import settings


class RealIPMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if getattr(settings, "TRUST_X_REAL_IP", False):
            ip = request.META.get("HTTP_X_REAL_IP", "").strip()
            if ip:
                request.META["REMOTE_ADDR"] = ip
        return self.get_response(request)
