"""Inbox UI polish: tab counts, empty states, owner chip, JS strings, image previews."""

import datetime as dt
import json
import re

import pytest
from django.urls import reverse
from django.utils import timezone

from core.constants import DataLevel, Module
from crm.models import Lead
from messaging.tests.factories import ChannelAccountFactory, ConversationFactory, InteractionFactory

pytestmark = pytest.mark.django_db
PERMS = ["messaging.view_conversation", "messaging.add_interaction", "crm.view_lead"]


@pytest.fixture
def agent(make_user):
    """A sales agent who sees their own chats."""
    return make_user(perms=PERMS, levels={Module.CRM: DataLevel.OWN}, name="Agent One")


@pytest.fixture
def conv(agent, branch):
    """One unread WhatsApp chat owned by the agent, with an open lead."""
    conversation = ConversationFactory(
        channel_account=ChannelAccountFactory(),
        branch=branch,
        customer__owner=agent,
        customer__name="Rahim Uddin",
    )
    InteractionFactory(
        conversation=conversation,
        body="Umrah package please",
        occurred_at=timezone.now() - dt.timedelta(minutes=5),
    )
    Lead.objects.create(
        customer=conversation.customer,
        source_id="WHATSAPP",
        service="HAJJ_UMRAH",
        owner=agent,
        branch=branch,
    )
    return conversation


def _strings(html: str) -> dict:
    match = re.search(r'<script id="inbox-strings" type="application/json">(.*?)</script>', html)
    assert match, "inbox-strings json_script missing"
    return json.loads(match.group(1))


def test_unread_tab_shows_count(client, agent, conv):
    client.force_login(agent)
    html = client.get(reverse("messaging:inbox")).content.decode()
    assert 'Unread <span class="mf-seg__count">1</span>' in html


def test_js_strings_carry_status_and_stage_labels(client, agent, conv):
    client.force_login(agent)
    strings = _strings(client.get(reverse("messaging:inbox")).content.decode())
    assert strings["statuses"]["DELIVERED"] == "Delivered"
    assert strings["stages"]["NEW"]
    assert strings["internal_note"] == "Internal note"


def test_empty_inbox_and_filtered_empty_differ(client, agent):
    client.force_login(agent)
    html = client.get(reverse("messaging:inbox")).content.decode()
    assert "No chats yet" in html
    filtered = client.get(reverse("messaging:inbox") + "?q=nobody").content.decode()
    assert "No conversations match these filters" in filtered
    assert "Clear filters" in filtered


def test_conversation_header_and_side_panel(client, agent, conv):
    client.force_login(agent)
    html = client.get(reverse("messaging:conversation", args=[conv.pk])).content.decode()
    assert "Assigned to" in html and "Agent One" in html
    assert 'id="inbox-side"' in html and 'href="#inbox-side"' in html
    assert "How sync works" not in html
    # Send is the one orange button on the page.
    assert html.count("btn btn-primary") == 1


def test_empty_thread_has_a_next_step(client, agent, branch):
    conversation = ConversationFactory(
        channel_account=ChannelAccountFactory(), branch=branch, customer__owner=agent
    )
    client.force_login(agent)
    html = client.get(reverse("messaging:conversation", args=[conversation.pk])).content.decode()
    assert "No messages yet" in html


def test_image_attachment_previews_through_the_view(client, make_user, post_webhook, wa_account):
    from customers.models import Customer
    from messaging.models import MessageAttachment
    from messaging.tests.conftest import load

    user = make_user(perms=PERMS, levels={Module.CRM: DataLevel.OWN})
    post_webhook(wa_account, load("whatsapp_image"))
    attachment = MessageAttachment.objects.get()
    conversation = attachment.interaction.conversation
    Customer.objects.filter(pk=conversation.customer_id).update(owner=user)
    client.force_login(user)
    html = client.get(reverse("messaging:conversation", args=[conversation.pk])).content.decode()
    url = reverse("messaging:attachment", args=[conversation.pk, attachment.pk])
    assert f'<img class="msg__image" src="{url}"' in html
    assert "/media/" not in html
