from django import forms
from django.contrib.auth import authenticate, password_validation
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from .models import Profile, User
from .validators import normalize_mobile, validate_nid


class StyledMixin:
    """Give every widget the platform's input class."""

    def _style(self):
        for name, field in self.fields.items():
            w = field.widget
            css = "check" if isinstance(w, forms.CheckboxInput) else "input"
            w.attrs.setdefault("class", css)
            if field.required and css == "input":
                w.attrs.setdefault("required", "required")


class RegisterForm(StyledMixin, forms.ModelForm):
    password1 = forms.CharField(label=_("Password"), widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label=_("Confirm password"), widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    accept_terms = forms.BooleanField(label=_("I accept the terms of use and the privacy policy"))

    class Meta:
        model = User
        fields = ["full_name", "email", "mobile"]
        widgets = {
            "full_name": forms.TextInput(attrs={"autocomplete": "name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "mobile": forms.TextInput(attrs={"autocomplete": "tel", "placeholder": "01XXXXXXXXX"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError(_("This email already has an identity. Log in and add a new account type instead."))
        return email

    def clean_mobile(self):
        mobile = normalize_mobile(self.cleaned_data["mobile"])
        if User.objects.filter(mobile=mobile).exists():
            raise ValidationError(_("This mobile number is already registered."))
        return mobile

    def clean(self):
        data = super().clean()
        p1, p2 = data.get("password1"), data.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", _("The two passwords do not match."))
        if p1:
            temp = User(email=data.get("email", ""), full_name=data.get("full_name", ""))
            try:
                password_validation.validate_password(p1, temp)
            except ValidationError as e:
                self.add_error("password1", e)
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


class LoginForm(StyledMixin, forms.Form):
    username = forms.CharField(label=_("Email or mobile number"),
                               widget=forms.TextInput(attrs={"autocomplete": "username", "autofocus": True}))
    password = forms.CharField(label=_("Password"), widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)
        self._style()

    def clean(self):
        data = super().clean()
        if data.get("username") and data.get("password"):
            self.user_cache = authenticate(self.request, username=data["username"], password=data["password"])
            if self.user_cache is None:
                raise ValidationError(_("Email, mobile number or password is not correct."))
        return data

    def get_user(self):
        return self.user_cache


class VerifyForm(StyledMixin, forms.Form):
    email_code = forms.CharField(label=_("Code sent to your email"), max_length=6, required=False,
                                 widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code"}))
    mobile_code = forms.CharField(label=_("Code sent to your mobile"), max_length=6, required=False,
                                  widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code"}))

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user and user.email_verified:
            del self.fields["email_code"]
        if user and user.mobile_verified:
            del self.fields["mobile_code"]
        self._style()


class ProfileCreateForm(StyledMixin, forms.ModelForm):
    """Fields asked for when a new account type is added."""

    BUSINESS_FIELDS = ["company_name", "trade_licence_no", "tin", "bin_number", "website"]

    class Meta:
        model = Profile
        fields = ["display_name", "sector", "bio", "company_name", "trade_licence_no", "tin", "bin_number", "website"]
        widgets = {"bio": forms.Textarea(attrs={"rows": 3})}
        labels = {"sector": _("Sector or area (optional)")}

    def __init__(self, *args, kind=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.kind = kind
        if kind not in (Profile.Kind.DEVELOPER, Profile.Kind.SERVICE):
            for f in self.BUSINESS_FIELDS:
                self.fields.pop(f)
        else:
            self.fields["company_name"].required = True
            self.fields["trade_licence_no"].required = True
            self.fields["display_name"].label = _("Contact person")
        if kind == Profile.Kind.SERVICE and not self.instance.pk:
            from services.models import ProviderInfo
            self.fields = {"provider_type": forms.ChoiceField(
                label=_("You are"), choices=ProviderInfo.TYPES, initial="shop", widget=forms.RadioSelect(attrs={"class": "check"}),
                help_text=_("Tutors, Quran teachers, helpers and nurses register as individuals: no trade licence needed.")),
                **self.fields}
            self.fields["company_name"].required = False
            self.fields["trade_licence_no"].required = False
        self._style()

    def clean(self):
        data = super().clean()
        if self.kind == Profile.Kind.SERVICE and "provider_type" in self.fields:
            if data.get("provider_type") == "individual":
                self.cleaned_data["display_name"] = data.get("display_name")
            else:
                for f in ("company_name", "trade_licence_no"):
                    if not data.get(f):
                        self.add_error(f, _("Needed for a shop or company."))
        return data


class ProfileEditForm(ProfileCreateForm):
    class Meta(ProfileCreateForm.Meta):
        fields = ProfileCreateForm.Meta.fields + ["avatar"]


class IdentityForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ["full_name", "nid_number", "preferred_language"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["nid_number"].required = False
        self._style()

    def clean_nid_number(self):
        nid = (self.cleaned_data.get("nid_number") or "").strip() or None
        if nid:
            validate_nid(nid)
            if User.objects.filter(nid_number=nid).exclude(pk=self.instance.pk).exists():
                raise ValidationError(_("This NID number is linked to another identity."))
        return nid


class ResetRequestForm(StyledMixin, forms.Form):
    username = forms.CharField(label=_("Email or mobile number"))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()


class ResetConfirmForm(StyledMixin, forms.Form):
    code = forms.CharField(label=_("Six-digit code"), max_length=6)
    password1 = forms.CharField(label=_("New password"), widget=forms.PasswordInput)
    password2 = forms.CharField(label=_("Confirm new password"), widget=forms.PasswordInput)

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self._style()

    def clean(self):
        data = super().clean()
        if data.get("password1") != data.get("password2"):
            self.add_error("password2", _("The two passwords do not match."))
        elif data.get("password1"):
            try:
                password_validation.validate_password(data["password1"], self.user)
            except ValidationError as e:
                self.add_error("password1", e)
        return data
