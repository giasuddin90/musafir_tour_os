"""Operations routes."""

from django.urls import path

from operations import views, views_public

app_name = "operations"
urlpatterns = [
    path("bookings/", views.BookingsView.as_view(), name="bookings"),
    path(
        "bookings/<uuid:pk>/<slug:action>/",
        views.BookingActionView.as_view(),
        name="booking-action",
    ),
    path("cases/", views.CaseListView.as_view(), name="case-list"),
    path("cases/<uuid:pk>/", views.CaseDetailView.as_view(), name="case-detail"),
    path("cases/<uuid:pk>/edit/", views.CaseEditView.as_view(), name="case-edit"),
    path("cases/<uuid:pk>/voucher/", views.CaseVoucherView.as_view(), name="case-voucher"),
    path(
        "cases/<uuid:pk>/voucher/share/",
        views.CaseVoucherShareView.as_view(),
        name="case-voucher-share",
    ),
    path("s/v/<str:token>/", views_public.shared_voucher, name="share-voucher"),
    path("cases/<uuid:pk>/do/<slug:action>/", views.CaseActionView.as_view(), name="case-action"),
    path(
        "cases/<uuid:pk>/documents/<int:doc>/file/",
        views.DocumentFileView.as_view(),
        name="document-file",
    ),
    path(
        "cases/<uuid:pk>/documents/<int:doc>/<slug:action>/",
        views.DocumentActionView.as_view(),
        name="document-action",
    ),
    path("tasks/", views.TaskListView.as_view(), name="tasks"),
    path("tasks/<int:pk>/done/", views.TaskDoneView.as_view(), name="task-done"),
    path("calendar/", views.CalendarView.as_view(), name="calendar"),
    path("settings/checklists/", views.ChecklistListView.as_view(), name="checklist-list"),
    path("settings/checklists/new/", views.ChecklistCreateView.as_view(), name="checklist-new"),
    path(
        "settings/checklists/<int:pk>/",
        views.ChecklistUpdateView.as_view(),
        name="checklist-edit",
    ),
]
