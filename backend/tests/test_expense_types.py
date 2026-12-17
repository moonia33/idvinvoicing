from decimal import Decimal

import pytest

from apps.ledger.expense_types import DEFAULT_EXPENSE_TYPES, ensure_expense_types
from apps.ledger.models import Category
from apps.payments.models import MoneyTransfer

from .conftest import post_json

pytestmark = pytest.mark.django_db


@pytest.fixture
def types(tenant):
    ensure_expense_types(tenant)
    return {c.tax_kind or c.name: c for c in Category.objects.filter(tenant=tenant)}


def test_new_tenant_gets_default_expense_types(api_client):
    resp = post_json(api_client, "/api/v1/tenants", {"name": "Antra veikla"})
    cats = Category.objects.filter(tenant_id=resp.json()["id"], kind="expense")
    assert [c.name for c in cats] == [name for name, _ in DEFAULT_EXPENSE_TYPES]
    assert {c.tax_kind for c in cats if c.tax_kind} == {"psd", "vsd"}


def test_ensure_is_idempotent(tenant, types):
    ensure_expense_types(tenant)
    assert Category.objects.filter(tenant=tenant).count() == len(DEFAULT_EXPENSE_TYPES)


def test_category_api_order_and_partial_update(api_client, types):
    new = post_json(
        api_client, "/api/v1/ledger/categories", {"kind": "expense", "name": "Mokymai"}
    ).json()
    assert new["position"] == len(DEFAULT_EXPENSE_TYPES) + 1
    cat = types["Kitos išlaidos"]
    resp = api_client.put(
        f"/api/v1/ledger/categories/{cat.id}",
        {"kind": "expense", "name": "Kita", "is_deductible": False},
        content_type="application/json",
    )
    assert resp.json()["position"] == cat.position and resp.json()["name"] == "Kita"
    names = [c["name"] for c in api_client.get("/api/v1/ledger/categories?kind=expense").json()]
    assert names[-2:] == ["Kita", "Mokymai"]


def test_tax_entry_gets_expense_type(api_client, types):
    resp = post_json(
        api_client,
        "/api/v1/ledger/entries",
        {
            "kind": "expense",
            "document_date": "2026-11-29",
            "amount_original": "80.00",
            "tax_kind": "psd",
            "tax_year": 2026,
        },
    )
    assert resp.json()["category_id"] == types["psd"].id


def test_supplier_default_type_used_for_purchase_and_entry(api_client, types, other_tenant):
    it = types["Kompiuterinės programos ir internetas"]
    foreign = Category.objects.create(tenant=other_tenant, kind="expense", name="X")
    bad = post_json(
        api_client, "/api/v1/suppliers", {"name": "H", "default_category_id": foreign.id}
    )
    assert bad.status_code == 400

    sup = post_json(
        api_client, "/api/v1/suppliers", {"name": "Hetzner", "default_category_id": it.id}
    ).json()
    assert sup["default_category_id"] == it.id

    purchase = post_json(
        api_client,
        "/api/v1/purchases",
        {
            "supplier_id": sup["id"],
            "document_date": "2026-11-01",
            "lines": [{"description": "VPS", "quantity": "1", "unit_price": "5.00"}],
        },
    ).json()
    assert purchase["category_id"] == it.id

    entry = post_json(
        api_client,
        "/api/v1/ledger/entries",
        {
            "kind": "expense",
            "document_date": "2026-11-02",
            "amount_original": "5.00",
            "counterparty_id": sup["id"],
        },
    ).json()
    assert entry["category_id"] == it.id
    rows = api_client.get("/api/v1/ledger/journal?year=2026&month=11").json()["rows"]
    assert any(r["category"] == it.name for r in rows)


def test_client_update_keeps_supplier_default_type(api_client, types):
    it = types["Telefono ir ryšio paslaugos"]
    c = post_json(
        api_client,
        "/api/v1/suppliers",
        {"name": "Telia", "is_client": True, "default_category_id": it.id},
    ).json()
    api_client.put(
        f"/api/v1/clients/{c['id']}", {"name": "Telia LT"}, content_type="application/json"
    )
    assert api_client.get("/api/v1/suppliers").json()[0]["default_category_id"] == it.id


def test_transfer_to_ledger_gets_tax_expense_type(api_client, tenant, types):
    t = MoneyTransfer.objects.create(
        tenant=tenant,
        source="import",
        direction="out",
        date="2026-11-03",
        amount=Decimal("80.00"),
        counterparty_name="Valstybinio socialinio draudimo fondo valdyba",
        reference="PSD imoka",
        external_id="psd-1",
    )
    hint = next(
        s
        for s in api_client.get("/api/v1/transfers/suggestions").json()
        if s["transfer_id"] == t.id
    )["ledger"]
    assert hint["category_id"] == types["psd"].id

    resp = post_json(
        api_client,
        f"/api/v1/transfers/{t.id}/ledger",
        {"kind": "expense", "tax_kind": "psd", "tax_year": 2026},
    )
    assert resp.status_code in (200, 201)
    t.refresh_from_db()
    assert t.ledger_entry.category_id == types["psd"].id


def test_service_category_must_be_expense_type(api_client, tenant, types):
    income = Category.objects.create(tenant=tenant, kind="income", name="Konsultacijos")
    body = {"name": "Domenas", "unit_price": "10.00", "is_purchase": True}
    assert (
        post_json(api_client, "/api/v1/services", {**body, "category_id": income.id}).status_code
        == 404
    )
    ok = post_json(api_client, "/api/v1/services", {**body, "category_id": types["Palūkanos"].id})
    assert ok.status_code == 201


def test_non_deductible_type_excluded_from_deductions(tenant, types):
    from apps.ledger.models import LedgerEntry
    from apps.ledger.services import journal_rows

    other = types["Kitos išlaidos"]
    other.is_deductible = False
    other.save()
    LedgerEntry.objects.create(
        tenant=tenant,
        kind="expense",
        category=other,
        document_date="2026-11-05",
        paid_date="2026-11-05",
        amount_original=Decimal("10.00"),
    )
    rows = journal_rows(tenant, 2026, 11)
    assert [r.deductible for r in rows if r.source == "entry"] == [False]
