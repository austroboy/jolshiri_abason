from django.urls import path

from . import views

app_name = "assistant"
urlpatterns = [
    path("", views.page, name="page"),
    path("ask/", views.ask, name="ask"),
    path("history/", views.history, name="history"),
    path("feedback/", views.feedback, name="feedback"),
    path("reset/", views.reset, name="reset"),
]
