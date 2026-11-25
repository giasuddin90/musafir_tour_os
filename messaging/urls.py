"""Messaging routes (contracts/routes.md Messaging, Webhooks; contracts/ajax.md inbox)."""

from django.urls import path

from messaging import views, views_api, views_inbox, views_settings, views_webhooks

app_name = "messaging"
urlpatterns = [
    path("inbox/", views_inbox.InboxView.as_view(), name="inbox"),
    path("inbox/<uuid:pk>/", views_inbox.ConversationView.as_view(), name="conversation"),
    path("inbox/<uuid:pk>/reply/", views_inbox.ReplyView.as_view(), name="reply"),
    path("inbox/<uuid:pk>/note/", views_inbox.NoteView.as_view(), name="note"),
    path("inbox/<uuid:pk>/take/", views_inbox.TakeView.as_view(), name="take"),
    path("inbox/<uuid:pk>/assign/", views_inbox.AssignView.as_view(), name="assign"),
    path(
        "inbox/<uuid:pk>/messages/<int:message_id>/retry/",
        views_inbox.RetryView.as_view(),
        name="retry",
    ),
    path(
        "inbox/<uuid:pk>/attachments/<int:attachment_id>/",
        views_inbox.AttachmentView.as_view(),
        name="attachment",
    ),
    path(
        "inbox/<uuid:pk>/attachments/<int:attachment_id>/save/",
        views_inbox.SaveAttachmentView.as_view(),
        name="attachment-save",
    ),
    path("api/inbox/", views_api.inbox_poll, name="api-inbox"),
    path("api/inbox/<uuid:pk>/messages/", views_api.conversation_poll, name="api-messages"),
    path("api/inbox/<uuid:pk>/reply/", views_api.conversation_reply, name="api-reply"),
    path(
        "api/inbox/<uuid:pk>/messages/<int:message_id>/retry/",
        views_api.conversation_retry,
        name="api-retry",
    ),
    path("api/inbox/<uuid:pk>/presence/", views_api.conversation_presence, name="api-presence"),
    path("api/inbox/<uuid:pk>/take/", views_api.conversation_take, name="api-take"),
    path("customers/<uuid:pk>/messages/", views.TimelineEntryView.as_view(), name="timeline-entry"),
    path("webhooks/whatsapp/<int:account_id>/", views_webhooks.whatsapp, name="webhook-whatsapp"),
    path(
        "webhooks/messenger/<int:account_id>/", views_webhooks.messenger, name="webhook-messenger"
    ),
    path("settings/channels/", views_settings.ChannelListView.as_view(), name="channel-list"),
    path("settings/channels/new/", views_settings.ChannelCreateView.as_view(), name="channel-new"),
    path(
        "settings/channels/<int:pk>/",
        views_settings.ChannelUpdateView.as_view(),
        name="channel-edit",
    ),
]
