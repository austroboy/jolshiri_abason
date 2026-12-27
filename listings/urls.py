from django.urls import path

from . import views

app_name = "listings"
urlpatterns = [
    path("", views.search, name="search"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/save/", views.toggle_save, name="toggle_save"),
    path("<int:pk>/compare/", views.toggle_compare, name="toggle_compare"),
    path("compare/", views.compare, name="compare"),
    path("saved/", views.saved, name="saved"),
    path("searches/save/", views.save_search, name="save_search"),
    path("searches/<int:pk>/delete/", views.delete_search, name="delete_search"),
    path("mine/", views.my_properties, name="my_properties"),
    path("my/", views.my_properties, name="mine"),
    path("new/", views.create, name="create"),
    path("new/<str:kind>/", views.create, name="create_kind"),
    path("<int:pk>/edit/", views.edit, name="edit"),
    path("<int:pk>/photos/", views.photos, name="photos"),
    path("<int:pk>/documents/", views.upload_document, name="upload_document"),
    path("<int:pk>/action/", views.action, name="action"),
    path("document/<int:pk>/", views.ownership_document, name="document"),
    path("staff/", views.review_queue, name="review_queue"),
    path("staff/<int:pk>/", views.review, name="review"),
]
