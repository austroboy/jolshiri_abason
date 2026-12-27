from django.urls import path

from . import views

app_name = "operations"
urlpatterns = [
    path("help/", views.help_center, name="help"),
    path("p/<slug:slug>/", views.page, name="page"),
    path("support/", views.support, name="support"),
    path("support/new/", views.ticket_new, name="ticket_new"),
    path("support/<int:pk>/", views.ticket, name="ticket"),
    path("support/file/<int:pk>/", views.ticket_file, name="ticket_file"),
    path("report/<str:key>/<int:pk>/", views.report, name="report"),
    path("gate/passes/", views.passes, name="passes"),
    path("gate/passes/<int:pk>/", views.pass_detail, name="pass_detail"),
    path("gate/p/<str:token>/", views.pass_public, name="pass_public"),
    path("gate/desk/", views.gate_desk, name="gate_desk"),
    path("gate/check/<str:code>/", views.gate_desk, name="gate_check"),
    path("ops/", views.dashboard, name="dashboard"),
    path("ops/broadcast/", views.broadcast, name="broadcast"),
    path("ops/tickets/", views.tickets, name="tickets"),
    path("ops/moderation/", views.moderation, name="moderation"),
    path("ops/reviews/", views.reviews, name="reviews"),
    path("ops/audit/", views.audit_log, name="audit"),
    path("ops/content/", views.content, name="content"),
    path("ops/content/page/new/", views.page_edit, name="page_new"),
    path("ops/content/page/<int:pk>/", views.page_edit, name="page_edit"),
    path("ops/content/faq/new/", views.faq_edit, name="faq_new"),
    path("ops/content/faq/<int:pk>/", views.faq_edit, name="faq_edit"),
    path("ops/content/notice/new/", views.notice_edit, name="notice_new"),
    path("ops/content/notice/<int:pk>/", views.notice_edit, name="notice_edit"),
]
