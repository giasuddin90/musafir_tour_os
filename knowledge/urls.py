"""Knowledge base routes."""

from django.urls import path

from knowledge import views

app_name = "knowledge"
urlpatterns = [
    path("knowledge/", views.ArticleListView.as_view(), name="list"),
    path("knowledge/new/", views.ArticleCreateView.as_view(), name="new"),
    path("knowledge/<uuid:pk>/", views.ArticleDetailView.as_view(), name="detail"),
    path("knowledge/<uuid:pk>/edit/", views.ArticleEditView.as_view(), name="edit"),
    path("knowledge/<uuid:pk>/delete/", views.ArticleDeleteView.as_view(), name="delete"),
]
