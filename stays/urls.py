from django.urls import path

from . import views

app_name = "stays"
urlpatterns = [
    path("", views.search, name="search"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/quote/", views.quote, name="quote"),
    path("<int:pk>/reserve/", views.reserve, name="reserve"),
    path("booking/<int:pk>/checkout/", views.checkout, name="checkout"),
    path("booking/<int:pk>/", views.booking, name="booking"),
    path("booking/<int:pk>/change/", views.change_dates, name="change"),
    path("my/", views.my_bookings, name="my_bookings"),
    path("host/", views.host_dashboard, name="host_dashboard"),
    path("host/new/", views.listing_form, name="host_new"),
    path("host/<int:pk>/edit/", views.listing_form, name="host_edit"),
    path("host/<int:pk>/photos/", views.host_photos, name="host_photos"),
    path("host/<int:pk>/calendar/", views.host_calendar, name="host_calendar"),
    path("host/<int:pk>/action/", views.host_action, name="host_action"),
    path("host/payout-account/", views.payout_account, name="payout_account"),
    path("host/earnings/", views.earnings, name="earnings"),
    path("ical/<int:pk>/<str:token>.ics", views.ical, name="ical"),
    path("staff/review/", views.staff_review, name="staff_review"),
    path("staff/payouts/", views.staff_payouts, name="staff_payouts"),
    path("staff/guests/", views.guest_register, name="guest_register"),
]
