from django.urls import path

from . import views

app_name = "payments"
urlpatterns = [
    path("fees/", views.fees, name="fees"),
    path("pay/", views.pay_membership, name="pay_registration"),
    path("history/", views.history, name="history"),
    path("return/<str:outcome>/", views.gateway_return, name="gateway_return"),
    path("ipn/", views.ipn, name="ipn"),
    path("result/<str:tran_id>/", views.result, name="result"),
    path("result/<str:tran_id>/recheck/", views.recheck, name="recheck"),
    path("receipt/<str:tran_id>/", views.receipt, name="receipt"),
    path("demo-gateway/<str:tran_id>/", views.mock_gateway, name="mock_gateway"),
]
