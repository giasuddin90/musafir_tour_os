"""Auth and staff settings routes (contracts/routes.md Auth, Settings)."""

from django.urls import path

from users import views, views_settings

app_name = "users"
urlpatterns = [
    path("auth/sign-in/", views.sign_in, name="sign-in"),
    path("auth/sign-out/", views.sign_out, name="sign-out"),
    path("me/", views.me, name="me"),
    path("me/password/", views.password_change, name="password-change"),
    path("settings/users/", views_settings.UserListView.as_view(), name="user-list"),
    path("settings/users/new/", views_settings.UserCreateView.as_view(), name="user-new"),
    path("settings/users/<int:pk>/", views_settings.UserUpdateView.as_view(), name="user-edit"),
    path(
        "settings/users/<int:pk>/reset-password/",
        views_settings.ResetPasswordView.as_view(),
        name="reset-password",
    ),
    path("settings/roles/", views_settings.RoleListView.as_view(), name="role-list"),
    path("settings/roles/new/", views_settings.RoleCreateView.as_view(), name="role-new"),
    path("settings/roles/<int:pk>/", views_settings.RoleUpdateView.as_view(), name="role-edit"),
]
