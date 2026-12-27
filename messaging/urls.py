from django.urls import path

from . import views

app_name = "messaging"
urlpatterns = [
    path("", views.inbox, name="inbox"),
    path("list/", views.inbox_list, name="inbox_list"),
    path("search/", views.search, name="search"),
    path("settings/", views.preferences, name="preferences"),
    path("start/<int:profile_pk>/", views.start, name="start"),
    path("c/<int:pk>/", views.thread, name="thread"),
    path("c/<int:pk>/send/", views.send, name="send"),
    path("c/<int:pk>/poll/", views.poll, name="poll"),
    path("c/<int:pk>/typing/", views.typing, name="typing"),
    path("c/<int:pk>/action/", views.conv_action, name="conv_action"),
    path("m/<int:pk>/action/", views.message_action, name="message_action"),
    path("m/<int:pk>/file/", views.attachment, name="attachment"),
    path("staff/reports/", views.reports, name="reports"),
    path("staff/reports/<int:pk>/", views.report_detail, name="report"),
]
