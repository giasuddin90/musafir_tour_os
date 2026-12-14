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
        levels={Module.CUSTOMERS: DataLevel.COMPANY},
    )


def upload(client, customer, name="passport.pdf", content=PDF, doc_type="PASSPORT", **extra):
    return client.post(
        f"/customers/{customer.pk}/documents/upload/",
        {"doc_type": doc_type, "file": SimpleUploadedFile(name, content), **extra},
    )


def test_upload_form_has_no_traveller_and_marks_expiring_types(client, owner):
    customer = CustomerFactory(owner=owner)
    client.force_login(owner)
    html = client.get(f"/customers/{customer.pk}/documents/upload/").content.decode()
    assert 'name="traveller"' not in html
    assert 'data-expiring="OTHER PASSPORT VISA"' in html and "data-doc-expiry" in html


def test_upload_form_type_chips_and_drop_zone(client, owner):
    customer = CustomerFactory(owner=owner)
    client.force_login(owner)
    html = client.get(f"/customers/{customer.pk}/documents/upload/").content.decode()
    assert html.count('type="radio" name="doc_type"') == 6
    assert 'value="PASSPORT" checked' in html  # the usual case is picked already
    assert "bi-passport" in html and "data-drop" in html
    assert 'aria-describedby="id_file_help"' in html and 'id="id_file_help"' in html


def test_upload_page_lists_documents_already_on_file(client, owner, make_user):
    customer = CustomerFactory(owner=owner)
    client.force_login(owner)
    url = f"/customers/{customer.pk}/documents/upload/"
    assert "No documents on file yet." in client.get(url).content.decode()
    upload(client, customer, doc_type="PASSPORT", expiry_date="2020-01-31")
    upload(client, customer, "statement.pdf", doc_type="BANK_STATEMENT")
    html = client.get(url).content.decode()
    assert "Already on file" in html and "Bank statement" in html and "Expired 31 Jan 2020" in html
    support = make_user(
        perms=BASE[:2] + ["customers.view_customerdocument"],
        levels={Module.CUSTOMERS: DataLevel.COMPANY},
    )
    client.force_login(support)
    html = client.get(url).content.decode()
    assert "Bank statement" in html and "Expired 31 Jan 2020" not in html
    assert "Identity documents (passport, NID, visa, photo) are hidden" in html


@pytest.mark.parametrize(
    "doc_type, kept", [("PASSPORT", True), ("VISA", True), ("NID", False), ("PHOTO", False)]
)
def test_expiry_date_kept_only_for_expiring_types(client, owner, doc_type, kept):
    customer = CustomerFactory(owner=owner)
    client.force_login(owner)
    assert upload(client, customer, doc_type=doc_type, expiry_date="2030-01-31").status_code == 302
    expiry = CustomerDocument.objects.get().expiry_date
    assert (expiry is not None) is kept


def test_upload_and_private_serving(client, owner):
    customer = CustomerFactory(owner=owner)
    client.force_login(owner)
    assert upload(client, customer).status_code == 302
    document = CustomerDocument.objects.get()
    assert document.file.name.startswith("documents/") and "passport" not in document.file.name
    before = AuditEntry.objects.count()
    response = client.get(f"/customers/{customer.pk}/documents/{document.pk}/")
    assert response.status_code == 200 and response["Cache-Control"] == "private, no-store"
    assert response["X-Robots-Tag"].startswith("noindex")
    assert AuditEntry.objects.count() == before  # viewing is not audited


def test_rejects_bad_files(client, owner):
    customer = CustomerFactory(owner=owner)
    client.force_login(owner)
    assert upload(client, customer, "x.pdf", b"MZ" * 20).status_code == 200
    assert (
        upload(client, customer, "big.pdf", PDF + b"0" * (10 * 1024 * 1024 + 1)).status_code == 200
    )
    assert not CustomerDocument.objects.exists()


def test_identity_documents_hidden_and_numbers_masked(client, owner, make_user):
    customer = CustomerFactory(owner=owner)
    TravellerFactory(customer=customer, passport_number="EB1234567")
    client.force_login(owner)
    upload(client, customer)
    document = CustomerDocument.objects.get()
    support = make_user(perms=BASE, levels={Module.CUSTOMERS: DataLevel.COMPANY})
    client.force_login(support)
    html = client.get(f"/customers/{customer.pk}/").content.decode()
    assert "EB1234567" not in html and "67" in html
    assert "Identity documents are hidden" in html
    assert client.get(f"/customers/{customer.pk}/documents/{document.pk}/").status_code == 404
    client.force_login(owner)
    assert "EB1234567" in client.get(f"/customers/{customer.pk}/").content.decode()
