from datetime import date
from decimal import Decimal

import pytest

from apps.invoicing.models import Counterparty, Invoice, Service
from apps.payments.models import MoneyTransfer
from apps.tenancy.models import SellerProfile

from .conftest import post_json
from .test_camt import OWN, document, ntry, statement
from .test_matching import make_invoice, transfer, upload

pytestmark = pytest.mark.django_db

IBAN = "LT121000011101001000"


def set_mode(tenant, mode):
    SellerProfile.objects.filter(tenant=tenant).update(auto_invoice_mode=mode)


@pytest.fixture
def service(tenant):
    return Service.objects.create(tenant=tenant, name="IT konsultacijos", unit="val.", unit_price=1)


@pytest.fixture
def client_cp(tenant, service):
    return Counterparty.objects.create(
        tenant=tenant, name="UAB Klientas", iban=IBAN, default_service=service
    )


def xml_two_payments():
    return document(
        statement(
            OWN,
            [
                ntry("CRDT", "120.00", 5, "P1", party="UAB Klientas", iban=IBAN, text="avansas"),
                ntry("CRDT", "80.00", 3, "P2", party="UAB Klientas", iban=IBAN, text="avansas"),
                ntry("CRDT", "50.00", 4, "P3", party="Nepazistamas", text="kazkas"),
                ntry("DBIT", "10.00", 4, "P4", party="UAB Klientas", iban=IBAN),
            ],
        )
    )


def test_import_off_creates_nothing(api_client, tenant, client_cp):
    body = upload(api_client, xml_two_payments())
    assert body["auto_invoiced_count"] == 0
    assert not Invoice.objects.filter(tenant=tenant).exists()


def test_import_draft_mode_creates_drafts(api_client, tenant, client_cp, service):
    set_mode(tenant, "draft")
    body = upload(api_client, xml_two_payments())
    assert body["auto_invoiced_count"] == 2
    drafts = Invoice.objects.filter(tenant=tenant).order_by("total")
    assert [d.status for d in drafts] == [Invoice.Status.DRAFT] * 2
    assert [d.total for d in drafts] == [Decimal("80.00"), Decimal("120.00")]
    line = drafts[0].lines.get()
    assert line.description == service.name and line.unit == "val."
    t = MoneyTransfer.objects.get(external_id="P2|TP2")
    assert drafts[0].source_transfer_id == t.id and t.allocated_total == 0

    out = api_client.get(f"/api/v1/transfers/{t.id}").json()
    assert out["source_invoice_id"] == drafts[0].id and out["can_invoice"] is False

    # pakartotinis importas sąskaitų nekuria
    body = upload(api_client, xml_two_payments())
    assert body["auto_invoiced_count"] == 0
    assert Invoice.objects.filter(tenant=tenant).count() == 2


def test_issue_mode_dates_follow_chronology(api_client, tenant, client_cp):
    other = Counterparty.objects.create(tenant=tenant, name="Kitas")
    existing = make_invoice(tenant, other, 10, day=4)  # SF jau išrašyta 01-04
    set_mode(tenant, "issue")
    upload(api_client, xml_two_payments())
    new = Invoice.objects.filter(tenant=tenant, source_transfer__isnull=False).order_by("number")
    assert len(new) == 2
    # 01-03 mokėjimas – sąskaita 01-04 (paskutinė galima data), 01-05 – sava data
    assert [i.issue_date for i in new] == [date(2026, 1, 4), date(2026, 1, 5)]
    assert [i.number for i in new] == [existing.number + 1, existing.number + 2]
    for inv in new:
        assert inv.status == Invoice.Status.PAID
        p = inv.payments.get()
        assert p.paid_at == inv.source_transfer.date and p.transfer_id == inv.source_transfer_id
        assert inv.due_date == inv.issue_date


def test_issue_draft_from_transfer_allocates(api_client, tenant, client_cp):
    set_mode(tenant, "draft")
    upload(api_client, xml_two_payments())
    draft = Invoice.objects.get(tenant=tenant, total=Decimal("80.00"))
    make_invoice(tenant, client_cp, 10, day=9)
    r = post_json(api_client, f"/api/v1/invoices/{draft.id}/issue", {})
    assert r.status_code == 200, r.content
    draft.refresh_from_db()
    assert draft.issue_date == date(2026, 1, 9) and draft.status == Invoice.Status.PAID
    assert draft.payments.get().paid_at == date(2026, 1, 3)


def test_manual_invoice_from_transfer(api_client, tenant, service):
    client = Counterparty.objects.create(tenant=tenant, name="UAB Naujas")
    t = transfer(tenant, counterparty_name="Naujas", amount=Decimal("55.00"))
    url = f"/api/v1/transfers/{t.id}/invoice"
    r = post_json(api_client, url, {})
    assert r.status_code == 400  # nėra kliento
    r = post_json(api_client, url, {"client_id": client.id})
    assert r.status_code == 400  # nėra paslaugos
    r = post_json(
        api_client, url, {"client_id": client.id, "service_id": service.id, "issue": True}
    )
    assert r.status_code == 201, r.content
    body = r.json()
    assert body["status"] == "allocated" and body["counterparty_id"] == client.id
    assert body["source_invoice_label"].startswith("SF-")
    r = post_json(api_client, url, {"client_id": client.id, "service_id": service.id})
    assert r.status_code == 400  # antros sąskaitos tam pačiam mokėjimui nėra


def test_cannot_invoice_outgoing_or_foreign(api_client, tenant, other_tenant, service, client_cp):
    out = transfer(tenant, direction="out", counterparty=client_cp)
    r = post_json(api_client, f"/api/v1/transfers/{out.id}/invoice", {})
    assert r.status_code == 400
    foreign = Service.objects.create(tenant=other_tenant, name="X", unit_price=1)
    t = transfer(tenant, counterparty=client_cp)
    r = post_json(api_client, f"/api/v1/transfers/{t.id}/invoice", {"service_id": foreign.id})
    assert r.status_code == 404


def test_client_default_service(api_client, tenant, other_tenant, service):
    r = post_json(api_client, "/api/v1/clients", {"name": "A", "default_service_id": service.id})
    assert r.status_code == 201 and r.json()["default_service_id"] == service.id
    cid = r.json()["id"]
    foreign = Service.objects.create(tenant=other_tenant, name="X", unit_price=1)
    r = api_client.put(
        f"/api/v1/clients/{cid}",
        {"name": "A", "default_service_id": foreign.id},
        content_type="application/json",
    )
    assert r.status_code == 400
    # tiekėjo redagavimas numatytosios paslaugos neištrina
    r = api_client.put(
        f"/api/v1/suppliers/{cid}",
        {"name": "A", "is_client": True, "is_supplier": True},
        content_type="application/json",
    )
    assert r.status_code == 200
    assert Counterparty.objects.get(pk=cid).default_service_id == service.id


def test_foreign_currency_not_invoiced(api_client, tenant, client_cp):
    t = transfer(tenant, counterparty=client_cp, currency="PLN")
    r = post_json(api_client, f"/api/v1/transfers/{t.id}/invoice", {})
    assert r.status_code == 400


def test_issue_draft_keeps_saved_due_date(api_client, tenant, client_cp):
    set_mode(tenant, "draft")
    upload(api_client, xml_two_payments())
    draft = Invoice.objects.get(tenant=tenant, total=Decimal("80.00"))
    Invoice.objects.filter(pk=draft.pk).update(due_date=date(2026, 2, 1))
    r = post_json(api_client, f"/api/v1/invoices/{draft.id}/issue", {})
    assert r.status_code == 200, r.content
    assert r.json()["due_date"] == "2026-02-01"


def test_import_survives_number_collision(api_client, tenant, client_cp):
    other = Counterparty.objects.create(tenant=tenant, name="Kitas")
    make_invoice(tenant, other, 10, day=4)
    taken = make_invoice(tenant, other, 10, day=4)
    Invoice.objects.filter(pk=taken.pk).update(number=taken.number + 1)  # rankinė korekcija
    set_mode(tenant, "issue")
    body = upload(api_client, xml_two_payments())
    assert body["created_count"] == 4
    assert MoneyTransfer.objects.filter(tenant=tenant).count() == 4
