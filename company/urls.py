"""Company settings routes."""

from django.urls import path

from company import views

app_name = "company"
urlpatterns = [
    path("settings/company/", views.CompanyProfileView.as_view(), name="profile"),
    path("settings/preferences/", views.PreferencesView.as_view(), name="preferences"),
    path("settings/templates/", views.TemplateListView.as_view(), name="template-list"),
    path("settings/templates/new/", views.TemplateCreateView.as_view(), name="template-new"),
    path("settings/templates/<int:pk>/", views.TemplateUpdateView.as_view(), name="template-edit"),
]
