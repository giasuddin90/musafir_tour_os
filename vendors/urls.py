"""Vendor routes (contracts/routes.md Vendors)."""

from django.urls import path

from vendors import views

app_name = "vendors"
urlpatterns = [
    path("vendors/", views.VendorListView.as_view(), name="list"),
    path("vendors/new/", views.VendorCreateView.as_view(), name="new"),
    path("vendors/dues/", views.DuesView.as_view(), name="dues"),
    path(
        "vendors/refunds/<uuid:pk>/settle/", views.SettleRefundView.as_view(), name="refund-settle"
    ),
    path("vendors/<uuid:pk>/", views.VendorDetailView.as_view(), name="detail"),
    path("vendors/<uuid:pk>/edit/", views.VendorEditView.as_view(), name="edit"),
    path("vendors/<uuid:pk>/delete/", views.VendorDeleteView.as_view(), name="delete"),
    path("vendors/<uuid:pk>/payments/new/", views.VendorPaymentView.as_view(), name="payment-new"),
]
