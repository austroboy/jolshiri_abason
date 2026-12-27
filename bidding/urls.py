from django.urls import path

from . import views

app_name = "bidding"
urlpatterns = [
    path("mine/", views.my_tenders, name="my_tenders"),
    path("interior/", views.my_interior, name="my_interior"),
    path("new/<str:kind>/", views.tender_create, name="create"),
    path("<int:pk>/", views.tender, name="tender"),
    path("<int:pk>/action/", views.tender_action, name="action"),
    path("open/", views.tender_list, name="tender_list"),
    path("bids/", views.my_bids, name="my_bids"),
    path("bids/<int:pk>/withdraw/", views.withdraw_bid, name="withdraw"),
    path("bids/<int:pk>/file/", views.bid_file, name="bid_file"),
    path("portfolio/", views.portfolio, name="portfolio"),
    path("company/<int:pk>/", views.company, name="company"),
    path("projects/", views.projects, name="projects"),
    path("projects/<int:pk>/", views.project, name="project"),
    path("projects/<int:pk>/agreement/", views.agreement_file, name="agreement"),
    path("visits/", views.visits, name="visits"),
    path("visits/new/<int:property_pk>/", views.visit_request, name="visit_request"),
    path("visits/<int:pk>/action/", views.visit_action, name="visit_action"),
    path("staff/", views.review_queue, name="review_queue"),
]
