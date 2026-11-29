from datetime import date, timedelta

import pytest

from apps.invoicing.models import Invoice, RecurringTemplate
from apps.invoicing.services import add_months
from apps.invoicing.tasks import generate_recurring_invoices
from tests.conftest import post_json

pytestmark = pytest.mark.django_db


def test_add_months_edges():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2026, 12, 15), 1) == date(2027, 1, 15)
    assert add_months(date(2026, 1, 15), 12) == date(2027, 1, 15)


def test_recurring_generates_invoice(api_client, tenant, monkeypatch):
    cid = post_json(api_client, "/api/v1/clients", {"name": "K"}).json()["id"]
    resp = post_json(
        api_client,
        "/api/v1/recurring",
        {
            "client_id": cid,
            "frequency": "monthly",
            "next_run_date": str(date.today()),
            "lines": [{"description": "Abonementas", "unit_price": "99.00"}],
        },
    )
    assert resp.status_code == 201

    result = generate_recurring_invoices()
    assert result["created"] == 1
    inv = Invoice.objects.get()
    assert inv.status == "issued"
    assert inv.full_number.startswith("SF-")
    assert str(inv.total) == "99.00"

    tpl = RecurringTemplate.objects.get()
    assert tpl.next_run_date > date.today()


def test_recurring_auto_send(api_client, tenant, monkeypatch):
    sent = []
    monkeypatch.setattr("apps.invoicing.tasks.queue_invoice_email", lambda inv, to: sent.append(to))
    cid = post_json(api_client, "/api/v1/clients", {"name": "K", "email": "k@x.lt"}).json()["id"]
    post_json(
        api_client,
        "/api/v1/recurring",
        {
            "client_id": cid,
            "frequency": "monthly",
            "next_run_date": str(date.today() - timedelta(days=1)),
            "auto_send": True,
            "lines": [{"description": "Abonementas", "unit_price": "10.00"}],
        },
    )
    result = generate_recurring_invoices()
    assert result["queued_emails"] == 1
    assert sent == ["k@x.lt"]


def test_recurring_future_not_generated(api_client):
    cid = post_json(api_client, "/api/v1/clients", {"name": "K"}).json()["id"]
    post_json(
        api_client,
        "/api/v1/recurring",
        {
            "client_id": cid,
            "frequency": "yearly",
            "next_run_date": str(date.today() + timedelta(days=30)),
            "lines": [{"description": "x", "unit_price": "10.00"}],
        },
    )
    assert generate_recurring_invoices()["created"] == 0


def _tpl_payload(cid, **extra):
    payload = {
        "client_id": cid,
        "frequency": "monthly",
        "next_run_date": str(date.today()),
        "lines": [
            {
                "description": "Svetainės priežiūra",
                "quantity": "2",
                "unit": "val.",
                "unit_price": "30.00",
            },
            {"description": "Talpinimas", "unit_price": "10.00"},
        ],
    }
    payload.update(extra)
    return payload


def test_recurring_multiple_lines_due_days_and_default_series(api_client, tenant):
    cid = post_json(api_client, "/api/v1/clients", {"name": "K"}).json()["id"]
    resp = post_json(api_client, "/api/v1/recurring", _tpl_payload(cid, due_days=7, notes="Ačiū"))
    assert resp.status_code == 201
    body = resp.json()
    assert body["series"] == "SF"
    assert body["total"] == "70.00"
    assert body["due_days"] == 7
    assert [line["description"] for line in body["lines"]] == ["Svetainės priežiūra", "Talpinimas"]

    generate_recurring_invoices()
    inv = Invoice.objects.get()
    assert inv.lines.count() == 2
    assert str(inv.total) == "70.00"
    assert inv.notes == "Ačiū"
    assert inv.due_date == date.today() + timedelta(days=7)


def test_recurring_get_and_update_replaces_lines(api_client, tenant):
    cid = post_json(api_client, "/api/v1/clients", {"name": "K"}).json()["id"]
    tid = post_json(api_client, "/api/v1/recurring", _tpl_payload(cid)).json()["id"]
    assert api_client.get(f"/api/v1/recurring/{tid}").json()["total"] == "70.00"

    payload = _tpl_payload(cid, frequency="quarterly")
    payload["lines"] = [{"description": "Nauja", "unit_price": "5.00"}]
    resp = api_client.put(f"/api/v1/recurring/{tid}", payload, content_type="application/json")
    assert resp.status_code == 200
    assert resp.json()["frequency"] == "quarterly"
    assert [line["description"] for line in resp.json()["lines"]] == ["Nauja"]


def test_recurring_validation(api_client, tenant):
    cid = post_json(api_client, "/api/v1/clients", {"name": "K"}).json()["id"]
    url = "/api/v1/recurring"
    assert post_json(api_client, url, _tpl_payload(cid, lines=[])).status_code == 400
    blank = [{"description": " ", "unit_price": "1.00"}]
    assert post_json(api_client, url, _tpl_payload(cid, lines=blank)).status_code == 400
    assert (
        post_json(
            api_client, url, _tpl_payload(cid, email_to="ne-pastas", auto_send=True)
        ).status_code
        == 400
    )
    assert post_json(api_client, url, _tpl_payload(cid, series="XX")).status_code == 400
    past_end = str(date.today() - timedelta(days=1))
    assert post_json(api_client, url, _tpl_payload(cid, end_date=past_end)).status_code == 400
    assert post_json(api_client, url, _tpl_payload(cid, due_days=-1)).status_code == 422
    assert RecurringTemplate.objects.count() == 0

    tid = post_json(api_client, url, _tpl_payload(cid)).json()["id"]
    resp = api_client.put(
        f"/api/v1/recurring/{tid}", _tpl_payload(cid, lines=[]), content_type="application/json"
    )
    assert resp.status_code == 400
    assert RecurringTemplate.objects.get().lines.count() == 2


def test_recurring_tenant_isolation(api_client, tenant, other_tenant):
    from apps.invoicing.models import Counterparty

    foreign = Counterparty.objects.create(tenant=other_tenant, name="Svetimas", is_client=True)
    assert post_json(api_client, "/api/v1/recurring", _tpl_payload(foreign.id)).status_code == 404
    cid = Counterparty.objects.create(tenant=other_tenant, name="S2", is_client=True).id
    tpl = RecurringTemplate.objects.create(
        tenant=other_tenant, client_id=cid, frequency="monthly", next_run_date=date.today()
    )
    assert api_client.get(f"/api/v1/recurring/{tpl.id}").status_code == 404


def test_recurring_stale_form_does_not_rewind_schedule(api_client, tenant):
    cid = post_json(api_client, "/api/v1/clients", {"name": "K"}).json()["id"]
    loaded = post_json(api_client, "/api/v1/recurring", _tpl_payload(cid)).json()
    generate_recurring_invoices()
    advanced = RecurringTemplate.objects.get().next_run_date
    assert advanced > date.today()

    payload = _tpl_payload(cid, notes="Nauja pastaba", loaded_next_run_date=loaded["next_run_date"])
    payload["next_run_date"] = loaded["next_run_date"]
    resp = api_client.put(
        f"/api/v1/recurring/{loaded['id']}", payload, content_type="application/json"
    )
    assert resp.status_code == 200
    tpl = RecurringTemplate.objects.get()
    assert tpl.next_run_date == advanced
    assert tpl.notes == "Nauja pastaba"
    assert generate_recurring_invoices()["created"] == 0


def test_recurring_end_date_enforced_before_issuing(api_client, tenant, monkeypatch):
    sent = []
    monkeypatch.setattr("apps.invoicing.tasks.queue_invoice_email", lambda inv, to: sent.append(to))
    cid = post_json(api_client, "/api/v1/clients", {"name": "K", "email": "k@x.lt"}).json()["id"]
    yesterday = str(date.today() - timedelta(days=1))
    post_json(
        api_client,
        "/api/v1/recurring",
        _tpl_payload(cid, next_run_date=yesterday, end_date=yesterday, auto_send=True),
    )
    assert generate_recurring_invoices()["created"] == 0
    assert Invoice.objects.count() == 0
    assert sent == []
    assert RecurringTemplate.objects.get().active is False


def test_recurring_pause_and_series_delete_guard(api_client, tenant):
    cid = post_json(api_client, "/api/v1/clients", {"name": "K"}).json()["id"]
    api_client.get("/api/v1/invoice-series")
    sid = post_json(api_client, "/api/v1/invoice-series", {"code": "AB"}).json()["id"]
    tid = post_json(api_client, "/api/v1/recurring", _tpl_payload(cid, series="AB")).json()["id"]
    assert api_client.delete(f"/api/v1/invoice-series/{sid}").status_code == 400

    resp = post_json(api_client, f"/api/v1/recurring/{tid}/active", {"active": False})
    assert resp.status_code == 200
    assert resp.json()["active"] is False
    assert api_client.delete(f"/api/v1/invoice-series/{sid}").status_code == 204


def test_recurring_completed_template_allows_unrelated_edit(api_client, tenant):
    cid = post_json(api_client, "/api/v1/clients", {"name": "K"}).json()["id"]
    today = str(date.today())
    tid = post_json(api_client, "/api/v1/recurring", _tpl_payload(cid, end_date=today)).json()["id"]
    generate_recurring_invoices()
    tpl = RecurringTemplate.objects.get()
    assert tpl.active is False and tpl.next_run_date > tpl.end_date

    payload = _tpl_payload(
        cid, next_run_date=str(tpl.next_run_date), end_date=today, active=False, notes="x"
    )
    resp = api_client.put(f"/api/v1/recurring/{tid}", payload, content_type="application/json")
    assert resp.status_code == 200
    payload["active"] = True
    resp = api_client.put(f"/api/v1/recurring/{tid}", payload, content_type="application/json")
    assert resp.status_code == 400


def test_recurring_email_validated_only_with_auto_send(api_client, tenant):
    cid = post_json(api_client, "/api/v1/clients", {"name": "K"}).json()["id"]
    resp = post_json(api_client, "/api/v1/recurring", _tpl_payload(cid, email_to="ne-pastas"))
    assert resp.status_code == 201
    assert RecurringTemplate.objects.get().email_to == ""


def test_recurring_cannot_reactivate_completed_template(api_client, tenant):
    cid = post_json(api_client, "/api/v1/clients", {"name": "K"}).json()["id"]
    today = str(date.today())
    tid = post_json(api_client, "/api/v1/recurring", _tpl_payload(cid, end_date=today)).json()["id"]
    generate_recurring_invoices()
    resp = post_json(api_client, f"/api/v1/recurring/{tid}/active", {"active": True})
    assert resp.status_code == 400
    assert RecurringTemplate.objects.get().active is False


def test_recurring_update_checks_effective_next_run_date(api_client, tenant):
    cid = post_json(api_client, "/api/v1/clients", {"name": "K"}).json()["id"]
    today = date.today()
    tid = post_json(api_client, "/api/v1/recurring", _tpl_payload(cid)).json()["id"]
    advanced = today + timedelta(days=40)
    RecurringTemplate.objects.filter(id=tid).update(next_run_date=advanced)
    payload = _tpl_payload(
        cid,
        next_run_date=str(today),
        loaded_next_run_date=str(today),
        end_date=str(today + timedelta(days=10)),
    )
    resp = api_client.put(f"/api/v1/recurring/{tid}", payload, content_type="application/json")
    assert resp.status_code == 400
    assert RecurringTemplate.objects.get().end_date is None
