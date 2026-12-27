from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import ValidationError

from .models import User
from .validators import normalize_mobile


class EmailOrMobileBackend(ModelBackend):
    """Log in with either the email address or the mobile number."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        login = (username or kwargs.get("email") or "").strip()
        if not login or not password:
            return None
        user = None
        if "@" in login:
            user = User.objects.filter(email__iexact=login).first()
        else:
            try:
                user = User.objects.filter(mobile=normalize_mobile(login)).first()
            except ValidationError:
                user = None
        if user is None:
            User().set_password(password)  # equalise timing
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
