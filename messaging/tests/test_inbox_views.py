"""T064: inbox views and JSON contracts."""

import datetime as dt

import pytest
from django.utils import timezone

from core.constants import DataLevel, Module
from crm.models import Lead
from crm.services import assign_lead
from messaging.tests.factories import ChannelAccountFactory, ConversationFactory, InteractionFactory

pytestmark = pytest.mark.django_db
PERMS = ["messaging.view_conversation", "messaging.add_interaction", "crm.view_lead"]


@pytest.fixture
def setup(make_user, branch):
    manager = make_user(
        perms=PERMS + ["crm.assign_lead"], levels={Module.CRM: DataLevel.TEAM}, name="Manager"
    )
    exec1 = make_user(
        perms=PERMS, levels={Module.CRM: DataLevel.OWN}, reports_to=manager, name="Exec1"
    )
    exec2 = make_user(
        perms=PERMS, levels={Module.CRM: DataLevel.OWN}, reports_to=manager, name="Exec2"
    )
    account = ChannelAccountFactory()
    conv = ConversationFactory(
        channel_account=account, branch=branch, customer__owner=exec1, customer__name="Rahim Uddin"
    )
    InteractionFactory(
        conversation=conv,
        body="Umrah package please",
        occurred_at=timezone.now() - dt.timedelta(minutes=5),
    )
    lead = Lead.objects.create(
        customer=conv.customer,
        source_id="WHATSAPP",
        service="HAJJ_UMRAH",
        owner=exec1,
        branch=branch,
    )
    return manager, exec1, exec2, conv, lead


def test_scope_and_unread(client, setup):
    manager, exec1, exec2, conv, lead = setup
    client.force_login(exec1)
    data = client.get("/api/inbox/").json()
    assert [c["id"] for c in data["conversations"]] == [str(conv.pk)]
    assert data["unread_total"] == 1 and data["conversations"][0]["unread"] == 1
    page = client.get(f"/inbox/{conv.pk}/")
    assert page.status_code == 200
    assert client.get("/api/inbox/").json()["unread_total"] == 0
    client.force_login(exec2)
    assert client.get("/api/inbox/").json()["conversations"] == []
    assert client.get(f"/inbox/{conv.pk}/").status_code == 404
    assert client.get(f"/api/inbox/{conv.pk}/messages/").status_code == 404
    client.force_login(manager)
    assert len(client.get("/api/inbox/").json()["conversations"]) == 1


def test_reassign_moves_conversation(client, setup):
    manager, exec1, exec2, conv, lead = setup
    assign_lead(lead, manager, user=exec2)
    client.force_login(exec2)
    assert client.get(f"/inbox/{conv.pk}/").status_code == 200
    client.force_login(exec1)
    assert client.get(f"/inbox/{conv.pk}/").status_code == 404


def test_filters_and_search(client, setup):
    manager, exec1, *_ = setup
    client.force_login(exec1)
    assert len(client.get("/api/inbox/?q=umrah").json()["conversations"]) == 1
    assert len(client.get("/api/inbox/?q=rahim").json()["conversations"]) == 1
    assert client.get("/api/inbox/?q=nothing").json()["conversations"] == []
    assert (
        len(
            client.get("/api/inbox/?channel=WHATSAPP&mine=1&unread=1&stage=NEW").json()[
                "conversations"
            ]
        )
        == 1
    )
    assert client.get("/api/inbox/?channel=MESSENGER").json()["conversations"] == []
    assert client.get("/inbox/?q=rahim&unread=1").status_code == 200


def test_unassigned_needs_permission(client, make_user, branch):
    conv = ConversationFactory(customer__owner=None, branch=branch)
    InteractionFactory(conversation=conv)
    plain = make_user(perms=["messaging.view_conversation"])
    picker = make_user(
        perms=["messaging.view_conversation", "messaging.view_unassigned_conversation"]
    )
    client.force_login(plain)
    assert client.get("/api/inbox/").json()["conversations"] == []
    client.force_login(picker)
    assert len(client.get("/api/inbox/?unassigned=1").json()["conversations"]) == 1
    response = client.post(f"/api/inbox/{conv.pk}/take/", content_type="application/json")
    assert response.json()["owner"]["id"] == picker.pk


def test_poll_reply_presence_and_retry_contracts(client, setup, django_capture_on_commit_callbacks):
    manager, exec1, exec2, conv, lead = setup
    client.force_login(exec1)
    poll = client.get(f"/api/inbox/{conv.pk}/messages/?after=0").json()
    assert poll["window"]["open"] is True and poll["messages"][0]["author"] == "Customer"
    with django_capture_on_commit_callbacks(execute=True):
        reply = client.post(
            f"/api/inbox/{conv.pk}/reply/", {"text": "Hello"}, content_type="application/json"
        )
    assert reply.status_code == 201 and reply.json()["message"]["direction"] == "OUTBOUND"
    empty = client.post(
        f"/api/inbox/{conv.pk}/reply/", {"text": ""}, content_type="application/json"
    )
    assert empty.status_code == 400 and empty.json()["error"]["code"] == "EMPTY_REPLY"
    msg_id = reply.json()["message"]["id"]
    retry = client.post(f"/api/inbox/{conv.pk}/messages/{msg_id}/retry/")
    assert retry.status_code == 409 and retry.json()["error"]["code"] == "NOT_FAILED"
    assert client.post(
        f"/api/inbox/{conv.pk}/presence/", {"typing": True}, content_type="application/json"
    ).json() == {"ok": True}
    client.force_login(manager)
    assert client.get(f"/api/inbox/{conv.pk}/messages/").json()["presence"][0]["typing"] is True


def test_pages_work_without_js(client, setup, django_capture_on_commit_callbacks):
    manager, exec1, exec2, conv, lead = setup
    client.force_login(exec1)
    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(f"/inbox/{conv.pk}/reply/", {"text": "Plain form reply"})
    assert response.status_code == 302
    assert client.post(f"/inbox/{conv.pk}/note/", {"text": "note"}).status_code == 302
    html = client.get(f"/inbox/{conv.pk}/").content.decode()
    assert "Plain form reply" in html and "Internal note" in html


def test_no_edit_or_delete_routes(client, setup):
    _m, exec1, _e2, conv, _l = setup
    client.force_login(exec1)
    message = conv.messages.first()
    assert client.post(f"/inbox/{conv.pk}/messages/{message.pk}/delete/").status_code == 404
    assert client.post(f"/inbox/{conv.pk}/messages/{message.pk}/edit/").status_code == 404


def test_attachment_download_needs_scope(client, setup, post_webhook, wa_account):
    from messaging.models import MessageAttachment
    from messaging.tests.conftest import load

    _m, exec1, exec2, _c, _l = setup
    post_webhook(wa_account, load("whatsapp_image"))
    attachment = MessageAttachment.objects.get()
    conv = attachment.interaction.conversation
    from customers.models import Customer

    Customer.objects.filter(pk=conv.customer_id).update(owner=exec1)
    client.force_login(exec1)
    assert client.get(f"/inbox/{conv.pk}/attachments/{attachment.pk}/").status_code == 200
    client.force_login(exec2)
    assert client.get(f"/inbox/{conv.pk}/attachments/{attachment.pk}/").status_code == 404
