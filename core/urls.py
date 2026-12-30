from django.urls import path

from . import views

app_name = "core"
urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("about/", views.StaticPage.as_view(template_name="core/about.html", slug="about"), name="about"),
    path("how-it-works/", views.StaticPage.as_view(template_name="core/how_it_works.html", slug="how-it-works"), name="how_it_works"),
    path("terms/", views.StaticPage.as_view(template_name="core/terms.html", slug="terms"), name="terms"),
    path("tools/", views.tools, name="tools"),
    path("privacy/", views.StaticPage.as_view(template_name="core/privacy.html", slug="privacy"), name="privacy"),
]
