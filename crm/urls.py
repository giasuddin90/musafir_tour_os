"""CRM routes (contracts/routes.md CRM, Settings)."""

from django.urls import path

from crm import views, views_api, views_report, views_settings

app_name = "crm"
urlpatterns = [
    path("leads/", views.LeadListView.as_view(), name="lead-list"),
    path("leads/board/", views.LeadBoardView.as_view(), name="lead-board"),
    path("leads/new/", views.LeadCreateView.as_view(), name="lead-new"),
    path("leads/<uuid:pk>/", views.LeadDetailView.as_view(), name="lead-detail"),
    path("leads/<uuid:pk>/edit/", views.LeadEditView.as_view(), name="lead-edit"),
    path("leads/<uuid:pk>/notes/", views.LeadNoteView.as_view(), name="lead-note"),
    path("leads/<uuid:pk>/stage/", views.LeadMoveFormView.as_view(), name="lead-stage"),
    path("leads/<uuid:pk>/assign/", views.LeadAssignView.as_view(), name="lead-assign"),
    path("leads/<uuid:pk>/lose/", views.LeadLoseView.as_view(), name="lead-lose"),
    path("leads/<uuid:pk>/reopen/", views.LeadReopenView.as_view(), name="lead-reopen"),
    path("leads/<uuid:pk>/move/", views_api.lead_move, name="lead-move"),
    path("leads/<uuid:pk>/score/", views_api.lead_score, name="lead-score"),
    path("leads/<uuid:pk>/score/set/", views.LeadScoreFormView.as_view(), name="lead-score-set"),
    path("crm/report/", views_report.CrmReportView.as_view(), name="report"),
    path(
        "crm/report/employees/",
        views_report.EmployeeReportView.as_view(),
        name="report-employees",
    ),
    path("crm/report/leads/", views_report.LeadReportView.as_view(), name="report-leads"),
    path("follow-ups/", views.FollowUpListView.as_view(), name="followup-list"),
    path("follow-ups/new/", views.FollowUpCreateView.as_view(), name="followup-new"),
    path("follow-ups/<int:pk>/edit/", views.FollowUpEditView.as_view(), name="followup-edit"),
    path("follow-ups/<int:pk>/done/", views.FollowUpDoneView.as_view(), name="followup-done"),
    path("follow-ups/<int:pk>/cancel/", views.FollowUpCancelView.as_view(), name="followup-cancel"),
    path("settings/assignment-rules/", views_settings.RuleListView.as_view(), name="rule-list"),
    path(
        "settings/assignment-rules/new/", views_settings.RuleCreateView.as_view(), name="rule-new"
    ),
    path(
        "settings/assignment-rules/<int:pk>/",
        views_settings.RuleUpdateView.as_view(),
        name="rule-edit",
    ),
    path(
        "settings/loss-reasons/",
        views_settings.LossReasonListView.as_view(),
        name="lossreason-list",
    ),
    path(
        "settings/loss-reasons/new/",
        views_settings.LossReasonCreateView.as_view(),
        name="lossreason-new",
    ),
    path(
        "settings/loss-reasons/<int:pk>/",
        views_settings.LossReasonUpdateView.as_view(),
        name="lossreason-edit",
    ),
    path(
        "settings/lead-sources/",
        views_settings.LeadSourceListView.as_view(),
        name="leadsource-list",
    ),
    path(
        "settings/lead-sources/new/",
        views_settings.LeadSourceCreateView.as_view(),
        name="leadsource-new",
    ),
    path(
        "settings/lead-sources/<int:pk>/",
        views_settings.LeadSourceUpdateView.as_view(),
        name="leadsource-edit",
    ),
    path(
        "settings/campaign-tags/",
        views_settings.CampaignTagListView.as_view(),
        name="campaigntag-list",
    ),
    path(
        "settings/campaign-tags/new/",
        views_settings.CampaignTagCreateView.as_view(),
        name="campaigntag-new",
    ),
    path(
        "settings/campaign-tags/<int:pk>/",
        views_settings.CampaignTagUpdateView.as_view(),
        name="campaigntag-edit",
    ),
]
