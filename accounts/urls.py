from django.urls import path

from . import views

app_name = "accounts"
urlpatterns = [
    path("register/", views.register, name="register"),
    path("verify/", views.verify, name="verify"),
    path("verify/resend/<str:purpose>/", views.resend_code, name="resend_code"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("logout-everywhere/", views.logout_everywhere, name="logout_everywhere"),
    path("profiles/", views.choose_profile, name="choose_profile"),
    path("profiles/add/<str:kind>/", views.add_profile, name="add_profile"),
    path("profiles/<int:pk>/switch/", views.switch_profile, name="switch_profile"),
    path("profiles/<int:pk>/", views.profile_public, name="profile_public"),
    path("profiles/close/", views.close_profile, name="close_profile"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("settings/", views.profile_settings, name="settings"),
    path("security/", views.security, name="security"),
    path("password-reset/", views.password_reset, name="password_reset"),
    path("password-reset/confirm/", views.password_reset_confirm, name="password_reset_confirm"),
]
