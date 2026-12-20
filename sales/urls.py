"""Sales routes (contracts/routes.md Sales, Public signed links; contracts/ajax.md)."""

from django.urls import path

from sales import views, views_api, views_payments, views_public, views_refunds, views_settings

app_name = "sales"
urlpatterns = [
    path("settings/services/", views_settings.ServiceListView.as_view(), name="service-list"),
    path("settings/services/new/", views_settings.ServiceCreateView.as_view(), name="service-new"),
    path(
        "settings/services/<int:pk>/",
        views_settings.ServiceDetailView.as_view(),
        name="service-detail",
    ),
    path(
        "settings/services/<int:pk>/edit/",
        views_settings.ServiceUpdateView.as_view(),
        name="service-edit",
    ),
    path(
        "settings/services/<int:pk>/delete/",
        views_settings.ServiceDeleteView.as_view(),
        name="service-delete",
    ),
    path("invoices/", views.InvoiceListView.as_view(), name="invoice-list"),
    path("invoices/new/", views.InvoiceFormView.as_view(), name="invoice-new"),
    path("invoices/<uuid:pk>/", views.InvoiceDetailView.as_view(), name="invoice-detail"),
    path("invoices/<uuid:pk>/edit/", views.InvoiceFormView.as_view(), name="invoice-edit"),
    path("invoices/<uuid:pk>/delete/", views.InvoiceDeleteView.as_view(), name="invoice-delete"),
    path("invoices/<uuid:pk>/confirm/", views.InvoiceConfirmView.as_view(), name="invoice-confirm"),
    path("invoices/<uuid:pk>/print/", views.InvoicePrintView.as_view(), name="invoice-print"),
    path("invoices/<uuid:pk>/share/", views.InvoiceShareView.as_view(), name="invoice-share"),
    path("invoices/<uuid:pk>/cancel/", views.InvoiceCancelView.as_view(), name="invoice-cancel"),
    path("invoices/<uuid:pk>/refund/", views.InvoiceRefundView.as_view(), name="invoice-refund"),
    path(
        "invoices/<uuid:pk>/lines/<int:line_id>/vendor-cost/",
        views.VendorCostView.as_view(),
        name="vendor-cost",
    ),
    path(
        "invoices/<uuid:pk>/lines/<int:line_id>/reissue/",
        views.ReissueView.as_view(),
        name="line-reissue",
    ),
    path(
        "invoices/<uuid:pk>/lines/<int:line_id>/refund/",
        views.RefundRequestView.as_view(),
        name="line-refund",
    ),
    path("refunds/", views_refunds.RefundListView.as_view(), name="refund-list"),
    path("refunds/<uuid:pk>/", views_refunds.RefundDetailView.as_view(), name="refund-detail"),
    path(
        "refunds/<uuid:pk>/approve/",
        views_refunds.ApproveRefundView.as_view(),
        name="refund-approve",
    ),
    path(
        "refunds/<uuid:pk>/reject/", views_refunds.RejectRefundView.as_view(), name="refund-reject"
    ),
    path(
        "refunds/<uuid:pk>/pay-out/", views_refunds.RefundPayoutView.as_view(), name="refund-payout"
    ),
    path(
        "customers/<uuid:pk>/credit/pay-out/",
        views_refunds.CreditPayoutView.as_view(),
        name="credit-payout",
    ),
    path("payments/", views_payments.PaymentListView.as_view(), name="payment-list"),
    path("payments/new/", views_payments.PaymentCreateView.as_view(), name="payment-new"),
    path("payments/<uuid:pk>/", views_payments.PaymentDetailView.as_view(), name="payment-detail"),
    path(
        "receipts/<uuid:pk>/print/", views_payments.ReceiptPrintView.as_view(), name="receipt-print"
    ),
    path(
        "refund-notes/<uuid:pk>/print/",
        views_payments.RefundNotePrintView.as_view(),
        name="refund-note-print",
    ),
    path("api/services/search/", views_api.service_search, name="api-service-search"),
    path("api/vendors/search/", views_api.vendor_search, name="api-vendor-search"),
    path("api/invoices/price/", views_api.invoice_price, name="api-invoice-price"),
    path(
        "api/invoices/<uuid:pk>/lines/<int:line_id>/reissue-preview/",
        views_api.reissue_preview,
        name="api-reissue-preview",
    ),
    path(
        "api/invoices/<uuid:pk>/lines/<int:line_id>/refund-preview/",
        views_api.refund_preview,
        name="api-refund-preview",
    ),
    path(
        "api/payments/duplicate-check/",
        views_api.payment_duplicate_check,
        name="api-payment-duplicate",
    ),
    path("s/i/<str:token>/", views_public.shared_invoice, name="share-invoice"),
    path("s/r/<str:token>/", views_public.shared_receipt, name="share-receipt"),
    path("s/n/<str:token>/", views_public.shared_refund_note, name="share-refund-note"),
]
