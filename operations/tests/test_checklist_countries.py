"""Checklist countries (Feature Scope 005): checklists link to countries, the right one loads
into each new case, and mandatory documents hold the case back while optional ones do not."""

import io

import pytest
from django.urls import reverse

from core.exceptions import DomainError
from core.models import Country
from operations import services
from operations.models import ChecklistTemplate, ServiceCase
from operations.seed import DEMO_CHECKLISTS, ensure_demo_checklists
from sales.tests.factories import make_invoice, visa_line

pytestmark = pytest.mark.django_db


@pytest.fixture
def demo_checklists(checklists):
    ensure_demo_checklists()


def _case(customer, seller, service_type, country, visa_type, details=None):
    line = visa_line(
        price="20000",
        description=f"{country} {visa_type}",
        details_raw=details or {"country": country, "visa_type": visa_type},
    )
    line["service_type"] = service_type
    invoice = make_invoice(customer, seller, [line])
    return ServiceCase.objects.get(invoice_line__invoice=invoice)


@pytest.mark.parametrize(
    "service_type,country,visa_type,expected",
    [
        ("VISA", "France", "Tourist", "Schengen tourist visa"),
        ("VISA", "Saudi Arabia", "Umrah", "Saudi Umrah visa"),
        ("VISA", "United Kingdom", "Student", "UK student visa (sample)"),
        ("VISA", "GB", "Visitor", "UK standard visitor visa"),
        ("VISA", "Malaysia", "Tourist", "Malaysia tourist visa (sample)"),
        ("VISA", "thailand", "Tourist", "Thailand tourist visa (sample)"),
        ("VISA", "Singapore", "Tourist", "Tourist visa (Asia)"),
        ("VISA", "Peru", "Tourist", "General visa"),
    ],
)
def test_the_right_checklist_loads_into_a_new_case(
    now, demo_checklists, customer, seller, service_type, country, visa_type, expected
):
    case = _case(customer, seller, service_type, country, visa_type)
    assert case.checklist.name == expected
    template = ChecklistTemplate.objects.get(name=expected)
    assert set(case.documents.values_list("name", flat=True)) == set(
        template.items.values_list("name", flat=True)
    )


def test_umrah_package_gets_the_package_checklist(now, demo_checklists, customer, seller):
    details = {"package": "Umrah 14 days (sample)"}
    case = _case(customer, seller, "HAJJ_UMRAH", "", "", details)
    assert case.checklist.name == "Hajj & Umrah package"


def test_inactive_countries_and_checklists_are_skipped(demo_checklists):
    ChecklistTemplate.objects.filter(name="Thailand tourist visa (sample)").update(is_active=False)
    assert services.match_checklist("VISA", "Thailand", "Tourist").name == "Tourist visa (Asia)"


def test_mandatory_documents_block_but_optional_ones_do_not(
    now, demo_checklists, customer, seller, officer
):
    from django.core.files.uploadedfile import SimpleUploadedFile

    case = _case(customer, seller, "VISA", "Malaysia", "Tourist")
    services.advance(case, officer)  # → Checklist
    services.advance(case, officer)  # → Documents
    pdf = b"%PDF-1.4\n%%EOF\n"
    mandatory = list(case.documents.filter(is_mandatory=True))
    optional = list(case.documents.filter(is_mandatory=False))
    assert mandatory and optional
    for doc in mandatory[1:]:
        services.upload_document(doc, SimpleUploadedFile("x.pdf", pdf, "application/pdf"), officer)
    with pytest.raises(DomainError) as err:
        services.advance(case, officer)
    assert err.value.code == "DOCUMENTS_MISSING" and mandatory[0].name in err.value.message
    for doc in optional:
        assert doc.name not in err.value.message
    services.upload_document(
        mandatory[0], SimpleUploadedFile("x.pdf", pdf, "application/pdf"), officer
    )
    services.advance(case, officer)  # optional documents still missing: fine
    assert case.stage == "VERIFICATION"


def test_demo_checklists_are_samples_and_added_once(checklists):
    assert ensure_demo_checklists() == len(DEMO_CHECKLISTS)
    assert ensure_demo_checklists() == 0
    for name, *_rest in DEMO_CHECKLISTS:
        assert "(sample)" in name
    uk = ChecklistTemplate.objects.get(name="UK student visa (sample)")
    assert list(uk.countries.values_list("code", flat=True)) == ["GB"]


def test_seed_links_standard_checklists_to_countries(checklists):
    schengen = ChecklistTemplate.objects.get(name="Schengen tourist visa")
    codes = set(schengen.countries.values_list("code", flat=True))
    assert {"DE", "FR", "CH", "NO"} <= codes and len(codes) == 29
    assert not ChecklistTemplate.objects.get(name="General visa").countries.exists()
    assert set(
        ChecklistTemplate.objects.get(name="Saudi Umrah visa").countries.values_list(
            "code", flat=True
        )
    ) == {"SA"}


def test_seed_runs_again_without_changes(checklists):
    from operations.seed import seed

    before = ChecklistTemplate.objects.count()
    seed({"demo": False}, io.StringIO())
    assert ChecklistTemplate.objects.count() == before


def test_checklist_form_saves_countries(client, officer):
    client.force_login(officer)
    japan = Country.objects.get(code="JP")
    korea = Country.objects.get(code="KR")
    response = client.post(
        reverse("operations:checklist-new"),
        {
            "name": "East Asia tourist (sample)",
            "service_type": "VISA",
            "countries": [japan.pk, korea.pk],
            "visa_type": "Tourist",
            "items": "Passport | Valid 6 months",
            "is_active": "on",
        },
    )
    assert response.status_code == 302
    template = ChecklistTemplate.objects.get(name="East Asia tourist (sample)")
    assert set(template.countries.all()) == {japan, korea}
    page = client.get(reverse("operations:checklist-edit", args=[template.pk]))
    assert page.status_code == 200
    assert f'value="{japan.pk}" selected' in page.content.decode()


def test_checklist_list_shows_countries_and_searches_them(client, officer, checklists):
    client.force_login(officer)
    page = client.get(reverse("operations:checklist-list")).content.decode()
    assert "Any country" in page and "more" in page
    found = client.get(reverse("operations:checklist-list"), {"q": "Malaysia"}).content.decode()
    assert "Tourist visa (Asia)" in found and "Schengen tourist visa" not in found


def test_checklist_pages_are_hidden_without_permission(client, make_user, checklists):
    template = ChecklistTemplate.objects.first()
    client.force_login(make_user())
    assert client.get(reverse("operations:checklist-list")).status_code == 404
    assert client.get(reverse("operations:checklist-edit", args=[template.pk])).status_code == 404
