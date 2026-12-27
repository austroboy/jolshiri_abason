from django.urls import path

from . import views

app_name = "verification"
urlpatterns = [
    path("", views.my_verification, name="mine"),
    path("submit/", views.submit, name="submit"),
    path("document/<int:pk>/", views.document, name="document"),
    path("document/<int:pk>/delete/", views.delete_document, name="delete_document"),
    path("staff/", views.queue, name="queue"),
    path("staff/<int:pk>/", views.review, name="review"),
]
