from django.urls import path

from . import views

app_name = "services"
urlpatterns = [
    path("", views.directory, name="directory"),
    path("shop/<int:pk>/", views.shop, name="shop"),
    path("staff/", views.staff_board, name="staff_board"),
    path("staff/offer/new/", views.staff_offer_new, name="staff_offer_new"),
    path("staff/offer/<int:pk>/edit/", views.staff_offer_new, name="staff_offer_edit"),
    path("staff/offer/<int:pk>/", views.staff_offer, name="staff_offer"),
    path("staff/need/new/", views.staff_need_new, name="staff_need_new"),
    path("staff/need/<int:pk>/", views.staff_need, name="staff_need"),
    path("requests/", views.my_requests, name="my_requests"),
    path("requests/new/", views.new_request, name="new_request"),
    path("requests/<int:pk>/", views.request_detail, name="request"),
    path("contracts/new/", views.contracts, name="new_contract"),
    path("shop-desk/", views.provider_requests, name="provider_requests"),
    path("shop-desk/services/", views.my_services, name="my_services"),
    path("shop-desk/jobs/", views.jobs, name="jobs"),
    path("shop-desk/contracts/", views.provider_contracts, name="provider_contracts"),
]
