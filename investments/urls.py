"""Investments, loans and investor portal routes."""

from django.urls import path

from investments import views

app_name = "investments"
urlpatterns = [
    path("investors/", views.InvestorListView.as_view(), name="investor-list"),
    path("investors/new/", views.InvestorFormView.as_view(), name="investor-new"),
    path(
        "investors/distributions/", views.DistributionListView.as_view(), name="distribution-list"
    ),
    path(
        "investors/distributions/<uuid:pk>/",
        views.DistributionDetailView.as_view(),
        name="distribution-detail",
    ),
    path("investors/<uuid:pk>/", views.InvestorDetailView.as_view(), name="investor-detail"),
    path("investors/<uuid:pk>/edit/", views.InvestorFormView.as_view(), name="investor-edit"),
    path(
        "investors/<uuid:pk>/investments/<slug:action>/",
        views.InvestmentActionView.as_view(),
        name="investment-action",
    ),
    path(
        "investors/<uuid:pk>/statements/<uuid:run>/",
        views.StatementView.as_view(),
        name="statement",
    ),
    path("loans/", views.LoanListView.as_view(), name="loan-list"),
    path("loans/new/", views.LoanCreateView.as_view(), name="loan-new"),
    path("loans/<uuid:pk>/", views.LoanDetailView.as_view(), name="loan-detail"),
    path("investor/", views.PortalView.as_view(), name="portal"),
    path(
        "investor/statements/<uuid:run>/",
        views.PortalStatementView.as_view(),
        name="portal-statement",
    ),
]
