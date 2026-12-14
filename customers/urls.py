"""Customer routes (contracts/routes.md Customers, contracts/ajax.md Customers)."""

from django.urls import path

from customers import views, views_api, views_duplicates

app_name = "customers"
urlpatterns = [
    path("customers/", views.CustomerListView.as_view(), name="list"),
    path("customers/new/", views.CustomerCreateView.as_view(), name="new"),
    path("customers/repeat/", views.RepeatServiceView.as_view(), name="repeat"),
    path("customers/duplicates/", views_duplicates.DuplicateListView.as_view(), name="duplicates"),
    path(
        "customers/duplicates/<int:pk>/merge/", views_duplicates.MergeView.as_view(), name="merge"
    ),
    path(
        "customers/duplicates/<int:pk>/not-duplicate/",
        views_duplicates.NotDuplicateView.as_view(),
        name="not-duplicate",
    ),
    path("customers/<uuid:pk>/", views.CustomerDetailView.as_view(), name="detail"),
    path("customers/<uuid:pk>/edit/", views.CustomerEditView.as_view(), name="edit"),
    path(
        "customers/<uuid:pk>/travellers/new/", views.TravellerView.as_view(), name="traveller-new"
    ),
    path(
        "customers/<uuid:pk>/travellers/<int:traveller_id>/",
        views.TravellerView.as_view(),
        name="traveller-edit",
    ),
    path(
        "customers/<uuid:pk>/documents/upload/",
        views.DocumentUploadView.as_view(),
        name="document-upload",
    ),
    path(
        "customers/<uuid:pk>/documents/<uuid:doc_pk>/",
        views.DocumentFileView.as_view(),
        name="document",
    ),
    path(
        "customers/<uuid:pk>/documents/<uuid:doc_pk>/edit/",
        views.DocumentEditView.as_view(),
        name="document-edit",
    ),
    path(
        "customers/<uuid:pk>/documents/<uuid:doc_pk>/delete/",
        views.DocumentDeleteView.as_view(),
        name="document-delete",
    ),
    path("customers/<uuid:pk>/consent/", views.ConsentView.as_view(), name="consent"),
    path("customers/<uuid:pk>/ledger/", views.CustomerLedgerView.as_view(), name="ledger"),
    path("api/customers/search/", views_api.customer_search, name="api-search"),
    path("api/customers/duplicate-check/", views_api.duplicate_check, name="api-duplicate-check"),
    path(
        "api/customers/<uuid:pk>/travellers/", views_api.customer_travellers, name="api-travellers"
    ),
]
