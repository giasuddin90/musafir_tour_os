"""Reports routes."""

from django.urls import path

from reports import views

app_name = "reports"
urlpatterns = [
    path("reports/", views.ReportIndexView.as_view(), name="index"),
    path("reports/<slug:key>/", views.ReportView.as_view(), name="report"),
    path("reports/<slug:key>/print/", views.ReportView.as_view(print_mode=True), name="print"),
]
