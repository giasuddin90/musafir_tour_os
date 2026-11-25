"""Audit trail route."""

from django.urls import path

from audit import views

app_name = "audit"
urlpatterns = [path("settings/audit/", views.AuditListView.as_view(), name="list")]
