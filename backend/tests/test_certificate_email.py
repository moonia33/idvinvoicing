import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.mail import get_connection as real_get_connection

from apps.mailer.models import EmailOutbox
from apps.mailer.tasks import process_outbox
from apps.tenancy.models import SellerProfile
from tests.conftest import post_json

pytestmark = pytest.mark.django_db

PDF = b"%PDF-1.7\n pazyma"


def _upload(client, content=PDF, name="pazyma.pdf"):
    f = SimpleUploadedFile(name, content, content_type="application/pdf")
    return client.post("/api/v1/profile/certificate", {"file": f})


def _issued_invoice(client, monkeypatch):
    monkeypatch.setattr("apps.invoicing.services.generate_invoice_pdf", lambda inv: b"%PDF-1.4")
    cid = post_json(client, "/api/v1/clients", {"name": "K", "email": "k@x.lt"}).json()["id"]
    inv = post_json(
        client,
        "/api/v1/invoices",
        {"client_id": cid, "lines": [{"description": "x", "unit_price": "10.00"}]},
    ).json()
    post_json(client, f"/api/v1/invoices/{inv['id']}/issue", {})
    return inv["id"]


def test_certificate_upload_download_delete(api_client, tenant):
    resp = _upload(api_client)
    assert resp.status_code == 200
    assert resp.json()["iv_certificate_pdf_name"] == "pazyma.pdf"
    assert bytes(SellerProfile.objects.get(tenant=tenant).iv_certificate_pdf) == PDF

    got = api_client.get("/api/v1/profile/certificate")
    assert got.status_code == 200
    assert got["Content-Type"] == "application/pdf"
    assert got.content == PDF
    assert api_client.get("/api/v1/profile").json()["iv_certificate_pdf_name"] == "pazyma.pdf"

    resp = api_client.delete("/api/v1/profile/certificate")
    assert resp.status_code == 200
    assert resp.json()["iv_certificate_pdf_name"] == ""
    assert api_client.get("/api/v1/profile/certificate").status_code == 404


@pytest.mark.parametrize(
    ("content", "detail"),
    [
        (b"<html>", "Pažyma turi būti PDF failas"),
        (b"%PDF-" + b"x" * (5 * 1024 * 1024), "per didelis"),
    ],
)
def test_certificate_rejects_non_pdf_and_too_large(api_client, tenant, content, detail):
    resp = _upload(api_client, content)
    assert resp.status_code == 400
    assert detail in resp.json()["detail"]


def test_certificate_is_tenant_scoped(api_client, tenant, client, db):
    from apps.tenancy.models import Tenant, TenantMembership, User

    _upload(api_client)
    other = User.objects.create(username="kitas", email="kitas@x.lt")
    t2 = Tenant.objects.create(name="Kita")
    TenantMembership.objects.create(user=other, tenant=t2, role=TenantMembership.Role.OWNER)
    SellerProfile.objects.create(tenant=t2, seller_name="Kitas")
    client.force_login(other)
    assert client.get("/api/v1/profile/certificate").status_code == 404


def test_send_with_cc_and_certificate(api_client, tenant, monkeypatch):
    _upload(api_client)
    inv_id = _issued_invoice(api_client, monkeypatch)
    resp = post_json(
        api_client,
        f"/api/v1/invoices/{inv_id}/send",
        {"cc": "buhaltere@x.lt; kitas@y.lt, buhaltere@x.lt", "attach_certificate": True},
    )
    assert resp.status_code == 200
    msg = EmailOutbox.objects.get()
    assert msg.cc == "buhaltere@x.lt,kitas@y.lt"
    assert msg.extra_attachment_name == "pazyma.pdf"

    monkeypatch.setattr(
        "apps.mailer.tasks.get_connection",
        lambda **kw: real_get_connection(backend="django.core.mail.backends.locmem.EmailBackend"),
    )
    monkeypatch.setattr("django.conf.settings.EMAIL_HOST", "smtp.local")
    assert process_outbox() == {"sent": 1, "failed": 0}
    sent = mail.outbox[0]
    assert sent.to == ["k@x.lt"]
    assert sent.cc == ["buhaltere@x.lt", "kitas@y.lt"]
    assert [a[0] for a in sent.attachments][1] == "pazyma.pdf"
    assert sent.attachments[1][1] == PDF


def test_send_without_certificate_and_cc_has_single_attachment(api_client, tenant, monkeypatch):
    _upload(api_client)
    inv_id = _issued_invoice(api_client, monkeypatch)
    assert post_json(api_client, f"/api/v1/invoices/{inv_id}/send", {}).status_code == 200
    msg = EmailOutbox.objects.get()
    assert msg.cc == ""
    assert msg.extra_attachment is None


def test_send_rejects_missing_certificate_and_bad_cc(api_client, tenant, monkeypatch):
    inv_id = _issued_invoice(api_client, monkeypatch)
    url = f"/api/v1/invoices/{inv_id}/send"
    resp = post_json(api_client, url, {"attach_certificate": True})
    assert resp.status_code == 400
    assert "pažyma neįkelta" in resp.json()["detail"]
    resp = post_json(api_client, url, {"cc": "ne-adresas"})
    assert resp.status_code == 400
    assert resp.json()["detail"] == "Neteisingas el. pašto adresas: ne-adresas"
    assert not EmailOutbox.objects.exists()
