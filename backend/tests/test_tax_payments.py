from decimal import Decimal

import pytest

from apps.invoicing.institutions import institution
from apps.invoicing.models import Counterparty
from apps.ledger.models import LedgerEntry
from apps.payments.models import MoneyTransfer

from .conftest import post_json

pytestmark = pytest.mark.django_db


def tax_entry(api_client, tax_kind="psd", amount="80.00", day="2026-11-29", **kw):
    body = {
        "kind": "expense",
        "document_date": day,
        "amount_original": amount,
        "tax_kind": tax_kind,
        "tax_year": 2026,
        **kw,
    }
    return post_json(api_client, "/api/v1/ledger/entries", body)


def sodra_transfer(tenant, amount="80.00", day="2026-11-03", **kw):
    values = {
        "direction": "out",
        "date": day,
        "amount": Decimal(amount),
        "counterparty_name": "Valstybinio socialinio draudimo fondo valdyba",
        "counterparty_iban": "LT447300010000000000",
        "reference": "PSD imoka",
        "external_id": f"x-{amount}-{day}",
        **kw,
    }
    return MoneyTransfer.objects.create(tenant=tenant, source="import", **values)


def test_manual_tax_entry_gets_institution(api_client, tenant):
    r = tax_entry(api_client, "gpm", deductible=True)
    assert r.status_code == 201
    body = r.json()
    vmi = Counterparty.objects.get(tenant=tenant, institution="vmi")
    assert vmi.code == "188659752" and not vmi.is_client and not vmi.is_supplier
    assert body["counterparty_id"] == vmi.id and body["counterparty"] == vmi.name
    assert body["deductible"] is False
    clients = api_client.get("/api/v1/clients").json()
    assert vmi.id not in {c["id"] for c in clients}


def test_entry_counterparty_link_and_tenant_check(api_client, tenant, other_tenant):
    cp = Counterparty.objects.create(tenant=tenant, name="Telia", is_supplier=True)
    foreign = Counterparty.objects.create(tenant=other_tenant, name="Svetimas")
    body = {"kind": "expense", "document_date": "2026-11-02", "amount_original": "10.00"}
    r = post_json(api_client, "/api/v1/ledger/entries", {**body, "counterparty_id": cp.id})
    assert r.status_code == 201 and r.json()["counterparty"] == "Telia"
    r = post_json(api_client, "/api/v1/ledger/entries", {**body, "counterparty_id": foreign.id})
    assert r.status_code == 404


def test_duplicate_in_same_month_needs_confirmation(api_client, tenant):
    assert tax_entry(api_client).status_code == 201
    r = tax_entry(api_client, day="2026-11-05")
    assert r.status_code == 409 and "PSD" in r.json()["detail"]
    assert tax_entry(api_client, day="2026-11-05", confirm_duplicate=True).status_code == 201
    assert tax_entry(api_client, day="2026-12-01").status_code == 201
    assert tax_entry(api_client, amount="0.48").status_code == 201
    assert tax_entry(api_client, tax_kind="vsd").status_code == 201


def test_manual_entry_warns_about_unlinked_bank_payment(api_client, tenant):
    t = sodra_transfer(tenant)
    dup = api_client.get("/api/v1/taxes/duplicates?tax_kind=psd&amount=80&date=2026-11-29").json()
    assert dup["transfers"] == [{"id": t.id, "date": "2026-11-03", "amount": "80.00"}]
    assert tax_entry(api_client).status_code == 409


def test_bank_payment_links_to_manual_entry(api_client, tenant):
    entry_id = tax_entry(api_client).json()["id"]
    t = sodra_transfer(tenant, day="2026-11-27")
    url = f"/api/v1/transfers/{t.id}/ledger"
    body = {"kind": "expense", "tax_kind": "psd", "tax_year": 2026}
    r = post_json(api_client, url, body)
    assert r.status_code == 409
    r = post_json(api_client, url, {**body, "link_entry_id": entry_id})
    assert r.status_code == 201 and r.json()["ledger_entry_id"] == entry_id
    assert LedgerEntry.objects.filter(tenant=tenant).count() == 1
    entry = LedgerEntry.objects.get(id=entry_id)
    assert str(entry.paid_date) == "2026-11-29"
    sodra = institution(tenant, "sodra")
    assert entry.contact_id == sodra.id
    sodra.refresh_from_db()
    t.refresh_from_db()
    assert sodra.iban == "LT447300010000000000" and t.counterparty_id == sodra.id
    summary = api_client.get("/api/v1/taxes/summary?year=2026").json()
    assert summary["psd"]["paid"] == "80.00"


def test_tax_payments_overview_and_transfer_hint(api_client, tenant):
    tax_entry(api_client, amount="50.00", day="2026-10-10")
    t = sodra_transfer(tenant)
    data = api_client.get("/api/v1/taxes/payments?year=2026").json()
    assert [e["amount_eur"] for e in data["entries"]] == ["50.00"]
    assert data["entries"][0]["transfer_id"] is None
    assert [(c["transfer_id"], c["tax_kind"]) for c in data["candidates"]] == [(t.id, "psd")]
    detail = api_client.get(f"/api/v1/transfers/{t.id}").json()
    assert detail["tax_kind_hint"] == "psd" and detail["tax_year_hint"] == 2026


def test_institution_counterparty_recognised_without_text(api_client, tenant):
    vmi = institution(tenant, "vmi")
    t = sodra_transfer(tenant, counterparty_name="X", reference="1311", counterparty=vmi)
    detail = api_client.get(f"/api/v1/transfers/{t.id}").json()
    assert detail["tax_kind_hint"] == "gpm"


def test_unlinking_keeps_manual_entry_and_its_tax_year(api_client, tenant):
    entry_id = tax_entry(api_client, tax_kind="vsd", tax_year=2025).json()["id"]
    t = sodra_transfer(tenant, reference="VSD", day="2026-11-20")
    body = {"kind": "expense", "tax_kind": "vsd", "tax_year": 2026, "link_entry_id": entry_id}
    assert post_json(api_client, f"/api/v1/transfers/{t.id}/ledger", body).status_code == 201
    assert LedgerEntry.objects.get(id=entry_id).tax_year == 2025
    assert api_client.delete(f"/api/v1/transfers/{t.id}/ledger").status_code == 200
    assert LedgerEntry.objects.filter(id=entry_id).exists()

    t2 = sodra_transfer(tenant, reference="VSD", day="2026-11-21")
    body["tax_year"] = None
    assert post_json(api_client, f"/api/v1/transfers/{t2.id}/ledger", body).status_code == 201
    assert api_client.delete(f"/api/v1/transfers/{t2.id}").status_code == 204
    assert LedgerEntry.objects.filter(id=entry_id, manual_link=False).exists()


def test_existing_contact_with_official_code_becomes_institution(tenant):
    own = Counterparty.objects.create(tenant=tenant, name="VMI", code="188659752")
    assert institution(tenant, "vmi").id == own.id
    assert Counterparty.objects.filter(tenant=tenant, code="188659752").count() == 1


def test_foreign_currency_transfer_has_no_tax_hint(api_client, tenant):
    t = sodra_transfer(tenant, currency="PLN")
    assert api_client.get(f"/api/v1/transfers/{t.id}").json()["tax_kind_hint"] == ""
    data = api_client.get("/api/v1/taxes/payments?year=2026").json()
    assert data["candidates"] == []


def test_link_requires_same_amount_and_fills_missing_tax_year(api_client, tenant):
    entry_id = tax_entry(api_client, tax_year=None).json()["id"]
    assert LedgerEntry.objects.get(id=entry_id).tax_year is None
    url = "/api/v1/transfers/{}/ledger"
    body = {"kind": "expense", "tax_kind": "psd", "tax_year": 2026, "link_entry_id": entry_id}
    other = sodra_transfer(tenant, amount="81.00")
    assert post_json(api_client, url.format(other.id), body).status_code == 400
    t = sodra_transfer(tenant)
    assert post_json(api_client, url.format(t.id), body).status_code == 201
    entry = LedgerEntry.objects.get(id=entry_id)
    assert entry.tax_year == 2026 and str(entry.paid_date) == "2026-11-29"
    summary = api_client.get("/api/v1/taxes/summary?year=2026").json()
    assert summary["psd"]["paid"] == "80.00"
