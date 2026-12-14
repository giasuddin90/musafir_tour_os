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


# --------------------------------------------------------------------------- open, edit, delete, history

MANAGE = BASE + [
    "customers.view_identity_documents",
    "customers.change_customerdocument",
    "customers.delete_customerdocument",
]


@pytest.fixture
def manager(make_user):
    return make_user(perms=MANAGE, levels={Module.CUSTOMERS: DataLevel.COMPANY})


def doc_url(customer, document, action=""):
    return f"/customers/{customer.pk}/documents/{document.pk}/{action}"


def test_document_links_open_in_a_new_tab(client, owner):
    customer = CustomerFactory(owner=owner)
    client.force_login(owner)
    upload(client, customer, doc_type="BANK_STATEMENT")
    document = CustomerDocument.objects.get()
    link = f'href="{doc_url(customer, document)}" target="_blank" rel="noopener"'
    assert link in client.get(f"/customers/{customer.pk}/?tab=documents").content.decode()
    assert link in client.get(f"/customers/{customer.pk}/documents/upload/").content.decode()


def test_upload_page_shows_edit_and_delete_only_with_permission(client, owner, manager):
    customer = CustomerFactory(owner=owner)
    client.force_login(owner)
    upload(client, customer, doc_type="BANK_STATEMENT")
    document = CustomerDocument.objects.get()
    page = f"/customers/{customer.pk}/documents/upload/"
    client.force_login(manager)
    html = client.get(page).content.decode()
    assert doc_url(customer, document, "edit/") in html
    assert doc_url(customer, document, "delete/") in html
    client.force_login(owner)  # can upload, cannot edit or delete
    html = client.get(page).content.decode()
    assert doc_url(customer, document, "edit/") not in html
    assert doc_url(customer, document, "delete/") not in html


def test_edit_changes_type_and_expiry_and_keeps_the_file(client, manager):
    customer = CustomerFactory(owner=manager)
    client.force_login(manager)
    upload(client, customer, doc_type="OTHER", expiry_date="2030-01-31")
    document = CustomerDocument.objects.get()
    old_file = document.file.name
    url = doc_url(customer, document, "edit/")
    html = client.get(url).content.decode()
    assert "Edit document" in html and 'value="OTHER" checked' in html and "2030-01-31" in html
    response = client.post(url, {"doc_type": "PASSPORT", "expiry_date": "2031-05-01"})
    assert response.status_code == 302
    assert response["Location"] == f"/customers/{customer.pk}/documents/upload/"
    document.refresh_from_db()
    assert document.doc_type == "PASSPORT" and str(document.expiry_date) == "2031-05-01"
    assert document.file.name == old_file


def test_edit_replaces_the_file_and_drops_expiry_for_types_without_one(client, manager):
    customer = CustomerFactory(owner=manager)
    client.force_login(manager)
    upload(client, customer, doc_type="PASSPORT", expiry_date="2030-01-31")
    document = CustomerDocument.objects.get()
    old_file = document.file.name
    response = client.post(
        doc_url(customer, document, "edit/"),
        {
            "doc_type": "PHOTO",
            "expiry_date": "2030-01-31",
            "file": SimpleUploadedFile("new.pdf", PDF),
        },
    )
    assert response.status_code == 302
    document.refresh_from_db()
    assert document.file.name != old_file and document.original_name == "new.pdf"
    assert document.expiry_date is None


def test_edit_rejects_a_bad_replacement_file(client, manager):
    customer = CustomerFactory(owner=manager)
    client.force_login(manager)
    upload(client, customer)
    document = CustomerDocument.objects.get()
    response = client.post(
        doc_url(customer, document, "edit/"),
        {"doc_type": "PASSPORT", "file": SimpleUploadedFile("x.pdf", b"MZ" * 20)},
    )
    assert response.status_code == 200
    document.refresh_from_db()
    assert document.original_name == "passport.pdf"


def test_delete_soft_deletes_and_hides_the_document(client, manager):
    customer = CustomerFactory(owner=manager)
    client.force_login(manager)
    upload(client, customer, doc_type="BANK_STATEMENT")
    document = CustomerDocument.objects.get()
    url = doc_url(customer, document, "delete/")
    assert client.get(url).status_code == 405
    response = client.post(url)
    assert response["Location"] == f"/customers/{customer.pk}/documents/upload/"
    assert not CustomerDocument.objects.exists()
    assert CustomerDocument.all_objects.get().deleted_by == manager
    assert client.get(doc_url(customer, document)).status_code == 404


def test_edit_and_delete_answer_404_without_permission(client, owner, make_user):
    customer = CustomerFactory(owner=owner)
    client.force_login(owner)
    upload(client, customer)
    document = CustomerDocument.objects.get()
    # Can edit and delete, but not see identity documents: a passport "doesn't exist".
    no_identity = make_user(
        perms=BASE + ["customers.change_customerdocument", "customers.delete_customerdocument"],
        levels={Module.CUSTOMERS: DataLevel.COMPANY},
    )
    for user in (owner, no_identity):
        client.force_login(user)
        assert client.get(doc_url(customer, document, "edit/")).status_code == 404
        assert client.post(doc_url(customer, document, "delete/")).status_code == 404
    assert CustomerDocument.objects.exists()


def test_upload_page_shows_document_activity(client, manager, make_user):
    customer = CustomerFactory(owner=manager)
    client.force_login(manager)
    page = f"/customers/{customer.pk}/documents/upload/"
    html = client.get(page).content.decode()
    assert "No document activity yet." in html
    assert '<details class="card-body">' in html  # collapsed until opened
    upload(client, customer, doc_type="OTHER", expiry_date="2030-01-31")
    upload(client, customer, "statement.pdf", doc_type="BANK_STATEMENT")
    upload(client, customer, "passport.pdf", doc_type="PASSPORT")
    other = CustomerDocument.objects.get(doc_type="OTHER")
    statement = CustomerDocument.objects.get(doc_type="BANK_STATEMENT")
    client.post(doc_url(customer, other, "edit/"), {"doc_type": "OTHER", "expiry_date": ""})
    client.post(doc_url(customer, statement, "delete/"))
    html = client.get(page).content.decode()
    assert "Uploaded Other" in html and "Uploaded Bank statement" in html
    assert "Edited Other" in html and "Expiry date: 31 Jan 2030 → —" in html
    assert "Deleted Bank statement" in html and "Uploaded Passport" in html
    assert str(manager) in html
    support = make_user(perms=BASE, levels={Module.CUSTOMERS: DataLevel.COMPANY})
    client.force_login(support)
    html = client.get(page).content.decode()
    assert "Deleted Bank statement" in html and "Uploaded Passport" not in html


def test_documents_tab_has_no_second_upload_button(client, owner):
    customer = CustomerFactory(owner=owner)
    client.force_login(owner)
    html = client.get(f"/customers/{customer.pk}/?tab=documents").content.decode()
    # The header's Upload document button (and its menu item on a phone) is enough.
    assert html.count(f'href="/customers/{customer.pk}/documents/upload/"') == 2
