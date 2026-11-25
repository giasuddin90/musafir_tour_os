"""T089: "Save to documents"."""

import pytest

from core.constants import DataLevel, Module
from core.exceptions import DomainError
from customers.models import Customer, CustomerDocument
from messaging.models import MessageAttachment
from messaging.services import save_attachment_to_vault
from messaging.tests.conftest import load

pytestmark = pytest.mark.django_db


def test_save_once_with_type(client, post_webhook, wa_account, make_user, monkeypatch):
    from messaging.providers.base import MediaFile

    monkeypatch.setattr(
        "messaging.providers.console.ConsoleChannel.fetch_media",
        lambda self, account, media_id: MediaFile(
            b"%PDF-1.4 statement", "application/pdf", "statement.pdf"
        ),
    )
    post_webhook(wa_account, load("whatsapp_document"))
    attachment = MessageAttachment.objects.get()
    staff = make_user(
        perms=[
            "messaging.view_conversation",
            "customers.add_customerdocument",
            "customers.view_customer",
        ],
        levels={Module.CRM: DataLevel.COMPANY},
    )
    Customer.objects.update(owner=staff)
    client.force_login(staff)
    conv = attachment.interaction.conversation
    response = client.post(
        f"/inbox/{conv.pk}/attachments/{attachment.pk}/save/", {"doc_type": "BANK_STATEMENT"}
    )
    assert response.status_code == 302
    document = CustomerDocument.objects.get()
    assert document.doc_type == "BANK_STATEMENT" and document.customer_id == conv.customer_id
    assert document.file.name.startswith("documents/")
    attachment.refresh_from_db()
    assert attachment.saved_document == document
    with pytest.raises(DomainError) as err:
        save_attachment_to_vault(attachment, "OTHER", None, staff)
    assert err.value.code == "ALREADY_SAVED"


def test_needs_permission(client, post_webhook, wa_account, make_user):
    post_webhook(wa_account, load("whatsapp_image"))
    attachment = MessageAttachment.objects.get()
    viewer = make_user(
        perms=["messaging.view_conversation"], levels={Module.CRM: DataLevel.COMPANY}
    )
    client.force_login(viewer)
    conv = attachment.interaction.conversation
    assert (
        client.post(
            f"/inbox/{conv.pk}/attachments/{attachment.pk}/save/", {"doc_type": "PHOTO"}
        ).status_code
        == 404
    )
