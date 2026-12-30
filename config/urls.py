from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Jolshiri Abashon administration"
admin.site.site_title = "Jolshiri Abashon"

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("i18n/", include("django.conf.urls.i18n")),
    path("accounts/", include("accounts.urls")),
    path("assistant/", include("assistant.urls")),
    path("payments/", include("payments.urls")),
    path("verification/", include("verification.urls")),
    path("property/", include("listings.urls")),
    path("map/", include("places.urls")),
    path("tenders/", include("bidding.urls")),
    path("messages/", include("messaging.urls")),
    path("stays/", include("stays.urls")),
    path("finance/", include("accounting.urls")),
    path("notifications/", include("notifications.urls")),
    path("", include("operations.urls")),
    path("services/", include("services.urls")),
    path("", include("core.urls")),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
