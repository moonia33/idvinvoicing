import pytest

pytestmark = pytest.mark.django_db


def _post(client, url, data):
    return client.post(url, data, content_type="application/json")


def test_overlong_service_code_is_422_with_message(api_client, tenant):
    resp = _post(
        api_client,
        "/api/v1/services",
        {"code": "X" * 51, "name": "Paslauga", "unit_price": "10"},
    )
    assert resp.status_code == 422
    assert resp.json()["detail"] == "Kodas: per ilgas (daugiausia 50 simb.)"


def test_overlong_service_code_on_update_is_422(api_client, tenant):
    sid = _post(api_client, "/api/v1/services", {"name": "Paslauga", "unit_price": "10"}).json()[
        "id"
    ]
    resp = api_client.put(
        f"/api/v1/services/{sid}",
        {"code": "X" * 51, "name": "Paslauga", "unit_price": "10"},
        content_type="application/json",
    )
    assert resp.status_code == 422


def test_too_large_price_is_422(api_client, tenant):
    resp = _post(api_client, "/api/v1/services", {"name": "Paslauga", "unit_price": "100000000000"})
    assert resp.status_code == 422
    assert resp.json()["detail"] == "Kaina: per didelė reikšmė"


def test_overlong_contact_name_is_422(api_client, tenant):
    resp = _post(api_client, "/api/v1/clients", {"name": "A" * 201, "is_client": True})
    assert resp.status_code == 422
    assert "Pavadinimas: per ilgas" in resp.json()["detail"]


def test_db_errors_are_not_500(api_client, tenant, monkeypatch):
    from django.db import DataError, IntegrityError

    from apps.invoicing import api as invoicing_api

    for exc, status in ((DataError, 400), (IntegrityError, 409)):

        def boom(*args, exc=exc, **kwargs):
            raise exc("db")

        monkeypatch.setattr(invoicing_api.Service.objects, "create", boom)
        resp = _post(api_client, "/api/v1/services", {"name": "Paslauga", "unit_price": "10"})
        assert resp.status_code == status
        assert isinstance(resp.json()["detail"], str)


def test_too_large_exchange_rate_is_422_but_existing_zero_rate_is_accepted():
    from decimal import Decimal

    from pydantic import TypeAdapter, ValidationError

    from apps.core.schema_types import Rate

    adapter = TypeAdapter(Rate)
    assert adapter.validate_python(Decimal("0")) == Decimal("0")
    with pytest.raises(ValidationError):
        adapter.validate_python(Decimal("1000000"))


@pytest.mark.parametrize(("password", "status"), [("p" * 79, 200), ("ą" * 40, 422)])
def test_smtp_password_must_fit_encrypted_column(api_client, tenant, password, status):
    resp = api_client.put(
        "/api/v1/mail/smtp",
        {"password": password},
        content_type="application/json",
    )
    assert resp.status_code == status
    if status == 422:
        assert resp.json()["detail"] == "Slaptažodis: per ilgas (daugiausia 79 simb.)"


def test_duplicate_expense_type_returns_existing_not_500(api_client, tenant):
    body = {"kind": "expense", "name": "Mano rūšis", "is_deductible": True}
    first = _post(api_client, "/api/v1/ledger/categories", body)
    second = _post(api_client, "/api/v1/ledger/categories", body)
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
