import pytest

from apps.invoicing.models import Counterparty

from .conftest import post_json
from .test_matching import transfer

pytestmark = pytest.mark.django_db

IBAN = "LT167300010001328377"


def url(t):
    return f"/api/v1/transfers/{t.id}/counterparty"


def test_creates_client_with_bank_iban(api_client, tenant):
    t = transfer(tenant, counterparty_name="RASA VISKANTAITĖ", counterparty_iban=IBAN)
    r = post_json(api_client, url(t), {"name": "Rasa Viskantaitė", "email": "rasa@example.com"})
    assert r.status_code == 201, r.content
    c = Counterparty.objects.get(tenant=tenant, name="Rasa Viskantaitė")
    assert (c.iban, c.email, c.is_client, c.is_supplier) == (IBAN, "rasa@example.com", True, False)
    assert r.json()["counterparty_id"] == c.id


def test_outgoing_creates_supplier(api_client, tenant):
    t = transfer(tenant, direction="out", counterparty_name="UAB Tiekejas")
    r = post_json(api_client, url(t), {"name": "UAB Tiekejas"})
    assert r.status_code == 201
    c = Counterparty.objects.get(tenant=tenant, name="UAB Tiekejas")
    assert (c.iban, c.is_client, c.is_supplier) == ("", False, True)


def test_reuses_existing_iban(api_client, tenant):
    existing = Counterparty.objects.create(
        tenant=tenant, name="Rasa V.", iban=IBAN, is_client=False, is_supplier=True
    )
    t = transfer(tenant, counterparty_iban=IBAN)
    r = post_json(api_client, url(t), {"name": "Rasa Viskantaitė"})
    assert r.status_code == 201
    existing.refresh_from_db()
    assert existing.is_client and r.json()["counterparty_id"] == existing.id
    assert Counterparty.objects.filter(tenant=tenant, institution="").count() == 1


def test_other_tenant_iban_not_reused(api_client, tenant, other_tenant):
    Counterparty.objects.create(tenant=other_tenant, name="Svetimas", iban=IBAN)
    t = transfer(tenant, counterparty_iban=IBAN)
    r = post_json(api_client, url(t), {"name": "Rasa"})
    assert r.status_code == 201
    assert Counterparty.objects.get(id=r.json()["counterparty_id"]).tenant == tenant


def test_rejects_already_assigned_and_blank_name(api_client, tenant, other_tenant):
    c = Counterparty.objects.create(tenant=tenant, name="X")
    t = transfer(tenant, counterparty=c)
    assert post_json(api_client, url(t), {"name": "Y"}).status_code == 400
    t2 = transfer(tenant)
    assert post_json(api_client, url(t2), {"name": "   "}).status_code == 400
    foreign = transfer(other_tenant)
    assert post_json(api_client, url(foreign), {"name": "Y"}).status_code == 404


def test_formatted_iban_reused(api_client, tenant):
    existing = Counterparty.objects.create(
        tenant=tenant, name="Rasa", iban="LT16 7300 0100 0132 8377"
    )
    t = transfer(tenant, counterparty_iban=IBAN)
    r = post_json(api_client, url(t), {"name": "Rasa Viskantaitė"})
    assert r.json()["counterparty_id"] == existing.id


def test_shared_iban_picks_by_name_or_creates(api_client, tenant):
    Counterparty.objects.create(tenant=tenant, name="Jonas Jonaitis", iban=IBAN)
    rasa = Counterparty.objects.create(tenant=tenant, name="Rasa Viskantaitė", iban=IBAN)
    t = transfer(tenant, counterparty_iban=IBAN)
    assert (
        post_json(api_client, url(t), {"name": "RASA VISKANTAITĖ"}).json()["counterparty_id"]
        == rasa.id
    )
    t2 = transfer(tenant, counterparty_iban=IBAN)
    new_id = post_json(api_client, url(t2), {"name": "Ona Onaitė"}).json()["counterparty_id"]
    assert Counterparty.objects.get(id=new_id).name == "Ona Onaitė"


def test_iban_from_form_overrides_bank(api_client, tenant):
    t = transfer(tenant, counterparty_iban="LT000")
    r = post_json(api_client, url(t), {"name": "Rasa", "iban": "lt16 7300 0100 0132 8377"})
    assert Counterparty.objects.get(id=r.json()["counterparty_id"]).iban == IBAN
