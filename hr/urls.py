"""HR & payroll routes."""

from django.urls import path, re_path

from hr import views, views_device

app_name = "hr"
urlpatterns = [
    path("hr/", views.HROverviewView.as_view(), name="overview"),
    path("hr/employees/", views.EmployeeListView.as_view(), name="employee-list"),
    path("hr/employees/new/", views.EmployeeCreateView.as_view(), name="employee-new"),
    path("hr/employees/<uuid:pk>/", views.EmployeeDetailView.as_view(), name="employee-detail"),
    path("hr/employees/<uuid:pk>/edit/", views.EmployeeEditView.as_view(), name="employee-edit"),
    path(
        "hr/employees/<uuid:pk>/documents/",
        views.EmployeeDocumentUploadView.as_view(),
        name="employee-document-new",
    ),
    path(
        "hr/employees/<uuid:pk>/documents/<int:doc>/",
        views.EmployeeDocumentDownloadView.as_view(),
        name="employee-document",
    ),
    path("hr/employees/<uuid:pk>/advances/", views.AdvanceCreateView.as_view(), name="advance-new"),
    path("hr/employees/<uuid:pk>/targets/", views.SalesTargetView.as_view(), name="target-new"),
    path("hr/attendance/", views.AttendanceView.as_view(), name="attendance"),
    path("hr/attendance/import/", views.AttendanceImportView.as_view(), name="attendance-import"),
    path("hr/leave/", views.LeaveListView.as_view(), name="leave-list"),
    path("hr/leave/new/", views.LeaveCreateView.as_view(), name="leave-new"),
    path("hr/leave/<uuid:pk>/decide/", views.LeaveDecideView.as_view(), name="leave-decide"),
    path("hr/payroll/", views.PayrollListView.as_view(), name="payroll-list"),
    path("hr/payroll/prepare/", views.PayrollPrepareView.as_view(), name="payroll-prepare"),
    path("hr/payroll/<uuid:pk>/", views.PayrollDetailView.as_view(), name="payroll-detail"),
    path(
        "hr/payroll/<uuid:pk>/approve/", views.PayrollApproveView.as_view(), name="payroll-approve"
    ),
    path("hr/payroll/<uuid:pk>/paid/", views.PayrollPaidView.as_view(), name="payroll-paid"),
    path("hr/payroll/<uuid:pk>/payslips/<int:slip>/", views.PayslipView.as_view(), name="payslip"),
    path("hr/me/", views.MyHRView.as_view(), name="me"),
    path("hr/me/check/", views.MyCheckView.as_view(), name="me-check"),
    path("hr/me/leave/", views.MyLeaveRequestView.as_view(), name="me-leave"),
    path(
        "hr/me/leave/<uuid:pk>/cancel/", views.MyLeaveCancelView.as_view(), name="me-leave-cancel"
    ),
    path("hr/me/payslips/<int:pk>/", views.MyPayslipView.as_view(), name="me-payslip"),
    path("settings/leave-types/", views.LeaveTypeListView.as_view(), name="leavetype-list"),
    path("settings/leave-types/new/", views.LeaveTypeCreateView.as_view(), name="leavetype-new"),
    path(
        "settings/leave-types/<int:pk>/",
        views.LeaveTypeUpdateView.as_view(),
        name="leavetype-edit",
    ),
    path("settings/hr-policy/", views.HRPolicyView.as_view(), name="policy"),
    path("hr/devices/", views.DeviceListView.as_view(), name="device-list"),
    path("hr/devices/new/", views.DeviceCreateView.as_view(), name="device-new"),
    path("hr/devices/<int:pk>/", views.DeviceUpdateView.as_view(), name="device-edit"),
    # ZKTeco ADMS push. The device builds these paths itself: no trailing slash, and some firmware
    # adds ".aspx".
    re_path(r"^iclock/cdata(?:\.aspx)?$", views_device.cdata, name="adms-cdata"),
    re_path(
        r"^iclock/(?:getrequest|devicecmd|ping)(?:\.aspx)?$", views_device.poll, name="adms-poll"
    ),
]
