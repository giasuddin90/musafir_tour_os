"""Root URL configuration. Each app's `urls.py` holds full paths (see contracts/routes.md)."""

from django.contrib import admin
from django.urls import include, path

from core import views, views_api, views_countries

core_patterns = (
    [
        path("", views.home, name="home"),
        path("api/notifications/", views_api.notifications, name="notifications"),
        path(
            "api/notifications/<int:pk>/read/",
            views_api.notification_read,
            name="notification-read",
        ),
        path(
            "api/notifications/read-all/",
            views_api.notifications_read_all,
            name="notifications-read-all",
        ),
        path("notifications/", views_api.notification_list, name="notification-list"),
        path("branding/logo/", views_api.company_logo, name="company-logo"),
        path(
            "settings/countries/",
            views_countries.CountryListView.as_view(),
            name="country-list",
        ),
        path(
            "settings/countries/new/",
            views_countries.CountryCreateView.as_view(),
            name="country-new",
        ),
        path(
            "settings/countries/<int:pk>/",
            views_countries.CountryUpdateView.as_view(),
            name="country-edit",
        ),
    ],
    "core",
)

urlpatterns = [
    path("healthz", views.healthz, name="healthz"),
    path("robots.txt", views.robots_txt, name="robots-txt"),
    path("admin/", admin.site.urls),
    path("", include(core_patterns)),
    path("", include("users.urls")),
    path("", include("company.urls")),
    path("", include("audit.urls")),
    path("", include("customers.urls")),
    path("", include("crm.urls")),
    path("", include("messaging.urls")),
    path("", include("vendors.urls")),
    path("", include("sales.urls")),
    path("", include("finance.urls")),
    path("", include("hr.urls")),
    path("", include("operations.urls")),
    path("", include("reports.urls")),
    path("", include("investments.urls")),
    path("", include("knowledge.urls")),
]
