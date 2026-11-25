"""T084: document vault."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from audit.models import AuditEntry
from core.constants import DataLevel, Module
from customers.models import CustomerDocument
from customers.tests.factories import CustomerFactory, TravellerFactory

pytestmark = pytest.mark.django_db
PDF = b"%PDF-1.4 passport"
BASE = [
    "customers.view_customer",
    "customers.add_customerdocument",
    "customers.view_customerdocument",
]


@pytest.fixture
def owner(make_user):
    return make_user(
        perms=BASE + ["customers.view_identity_documents"],
        levels={Module.CUSTOMERS: DataLevel.BRANCH},
    )


def upload(client, customer, name="passport.pdf", content=PDF, doc_type="PASSPORT"):
    return client.post(
        f"/customers/{customer.pk}/documents/upload/",
        {"doc_type": doc_type, "file": SimpleUploadedFile(name, content)},
    )


def test_upload_and_private_serving(client, owner, branch):
    customer = CustomerFactory(owner=owner, branch=branch)
    client.force_login(owner)
    assert upload(client, customer).status_code == 302
    document = CustomerDocument.objects.get()
    assert document.file.name.startswith("documents/") and "passport" not in document.file.name
    before = AuditEntry.objects.count()
    response = client.get(f"/customers/{customer.pk}/documents/{document.pk}/")
    assert response.status_code == 200 and response["Cache-Control"] == "private, no-store"
    assert response["X-Robots-Tag"].startswith("noindex")
    assert AuditEntry.objects.count() == before  # viewing is not audited


def test_rejects_bad_files(client, owner, branch):
    customer = CustomerFactory(owner=owner, branch=branch)
    client.force_login(owner)
    assert upload(client, customer, "x.pdf", b"MZ" * 20).status_code == 200
    assert (
        upload(client, customer, "big.pdf", PDF + b"0" * (10 * 1024 * 1024 + 1)).status_code == 200
    )
    assert not CustomerDocument.objects.exists()


def test_identity_documents_hidden_and_numbers_masked(client, owner, make_user, branch):
    customer = CustomerFactory(owner=owner, branch=branch)
    TravellerFactory(customer=customer, passport_number="EB1234567")
    client.force_login(owner)
    upload(client, customer)
    document = CustomerDocument.objects.get()
    support = make_user(perms=BASE, levels={Module.CUSTOMERS: DataLevel.BRANCH})
    client.force_login(support)
    html = client.get(f"/customers/{customer.pk}/").content.decode()
    assert "EB1234567" not in html and "67" in html
    assert "Identity documents are hidden" in html
    assert client.get(f"/customers/{customer.pk}/documents/{document.pk}/").status_code == 404
    client.force_login(owner)
    assert "EB1234567" in client.get(f"/customers/{customer.pk}/").content.decode()
