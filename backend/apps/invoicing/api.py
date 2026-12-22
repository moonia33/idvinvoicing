from datetime import date

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from ninja import Router, Status
from ninja.errors import HttpError

from apps.core.models import DocumentSequence
from apps.invoicing.from_transfer import allocate_source, source_issue_date
from apps.invoicing.models import (
    Counterparty,
    Invoice,
    InvoiceSeries,
    Payment,
    RecurringTemplate,
    Service,
)
from apps.invoicing.schemas import (
    ContactIn,
    ContactOut,
    InvoiceIn,
    InvoiceOut,
    InvoiceSeriesIn,
    InvoiceSeriesOut,
    IssueIn,
    PaymentIn,
    PaymentOut,
    RecurringActiveIn,
    RecurringIn,
    RecurringOut,
    SendIn,
    ServiceIn,
    ServiceOut,
)
from apps.invoicing.services import (
    default_series_code,
    generate_cash_doc_pdf,
    generate_invoice_pdf,
    issue_invoice,
    next_cash_doc_number,
)
from apps.payments.services import (
    delete_mirror_transfers,
    mirror_transfer_ids,
    sync_document_payment,
    transfer_for_invoice_payment,
)
from apps.tenancy.api import current_tenant
from apps.tenancy.models import Tenant

router = Router()


def get_client(tenant: Tenant, client_id: int) -> Counterparty:
    return get_object_or_404(Counterparty, id=client_id, tenant=tenant)


@router.get("/counterparties", response=list[ContactOut])
def list_counterparties(request):
    """Visi kontaktai – tiek klientai, tiek tiekėjai."""
    return Counterparty.objects.filter(tenant=current_tenant(request))


# --- Clients (kontaktai su is_client=True) ---


@router.get("/clients", response=list[ContactOut])
def list_clients(request):
    return Counterparty.objects.filter(tenant=current_tenant(request), is_client=True)


def _check_default_service(tenant: Tenant, service_id: int | None) -> None:
    if service_id is not None and not Service.objects.filter(tenant=tenant, id=service_id).exists():
        raise HttpError(400, "Paslauga nerasta")


@router.post("/clients", response={201: ContactOut})
def create_client(request, data: ContactIn):
    tenant = current_tenant(request)
    values = data.model_dump(exclude={"default_category_id"})
    _check_default_service(tenant, values["default_service_id"])
    values["is_client"] = True
    contact = Counterparty.objects.create(tenant=tenant, **values)
    return Status(201, contact)


@router.get("/clients/{client_id}", response=ContactOut)
def get_client_view(request, client_id: int):
    return get_client(current_tenant(request), client_id)


@router.put("/clients/{client_id}", response=ContactOut)
def update_client(request, client_id: int, data: ContactIn):
    tenant = current_tenant(request)
    client = get_client(tenant, client_id)
    values = data.model_dump(exclude={"default_category_id"})
    _check_default_service(tenant, values["default_service_id"])
    if not values["is_client"] and not values["is_supplier"]:
        # flag'ai nenurodyti (seni klientai) – paliekame esamus
        values["is_client"] = client.is_client
        values["is_supplier"] = client.is_supplier
    for key, value in values.items():
        setattr(client, key, value)
    client.save()
    return client


@router.delete("/clients/{client_id}", response={204: None})
def delete_client(request, client_id: int):
    get_client(current_tenant(request), client_id).delete()
    return Status(204, None)


def get_invoice(tenant: Tenant, invoice_id: int) -> Invoice:
    return get_object_or_404(
        Invoice.objects.select_related("client").prefetch_related("lines", "payments"),
        id=invoice_id,
        tenant=tenant,
    )


# --- Services (katalogas) ---


def get_service(tenant: Tenant, service_id: int) -> Service:
    return get_object_or_404(Service, id=service_id, tenant=tenant)


def _service_values(tenant: Tenant, data: ServiceIn) -> dict:
    from apps.ledger.models import Category

    values = data.model_dump()
    category_id = values.pop("category_id")
    if category_id:
        values["category"] = get_object_or_404(
            Category, id=category_id, tenant=tenant, kind=Category.Kind.EXPENSE
        )
    else:
        values["category"] = None
    return values


@router.get("/services", response=list[ServiceOut])
def list_services(request, all: bool = False, usage: str | None = None):
    qs = Service.objects.filter(tenant=current_tenant(request))
    if not all:
        qs = qs.filter(active=True)
    if usage == "sale":
        qs = qs.filter(is_sale=True)
    elif usage == "purchase":
        qs = qs.filter(is_purchase=True)
    return qs


@router.post("/services", response={201: ServiceOut})
def create_service(request, data: ServiceIn):
    tenant = current_tenant(request)
    service = Service.objects.create(tenant=tenant, **_service_values(tenant, data))
    return Status(201, service)


@router.put("/services/{service_id}", response=ServiceOut)
def update_service(request, service_id: int, data: ServiceIn):
    tenant = current_tenant(request)
    service = get_service(tenant, service_id)
    for key, value in _service_values(tenant, data).items():
        setattr(service, key, value)
    service.save()
    return service


@router.delete("/services/{service_id}", response={204: None})
def delete_service(request, service_id: int):
    get_service(current_tenant(request), service_id).delete()
    return Status(204, None)


# --- Invoices ---


# --- Invoice series ---


_default_series_code = default_series_code


def _check_series(tenant: Tenant, code: str) -> None:
    if not tenant.invoice_series_set.filter(code=code).exists():
        raise HttpError(400, f'Nežinoma serija „{code}" – sukurkite ją nustatymuose')


@router.get("/invoice-series", response=list[InvoiceSeriesOut])
def list_invoice_series(request):
    tenant = current_tenant(request)
    if not tenant.invoice_series_set.exists():
        tenant.invoice_series_set.create(code=_default_series_code(tenant), is_default=True)
    return tenant.invoice_series_set.all()


@router.post("/invoice-series", response={201: InvoiceSeriesOut})
def create_invoice_series(request, data: InvoiceSeriesIn):
    tenant = current_tenant(request)
    code = data.code.strip().upper()
    if not code or len(code) > 10 or not code.replace("-", "").isalnum():
        raise HttpError(400, "Serijos kodas – raidės/skaičiai, iki 10 simbolių")
    if tenant.invoice_series_set.filter(code=code).exists():
        raise HttpError(400, "Tokia serija jau egzistuoja")
    s = tenant.invoice_series_set.create(
        code=code, is_default=not tenant.invoice_series_set.exists()
    )
    return Status(201, s)


@router.post("/invoice-series/{series_id}/set-default", response=InvoiceSeriesOut)
def set_default_invoice_series(request, series_id: int):
    tenant = current_tenant(request)
    s = get_object_or_404(InvoiceSeries, id=series_id, tenant=tenant)
    tenant.invoice_series_set.update(is_default=False)
    s.is_default = True
    s.save(update_fields=["is_default"])
    profile = getattr(tenant, "profile", None)
    if profile:
        profile.invoice_series = s.code
        profile.save(update_fields=["invoice_series"])
    return s


@router.delete("/invoice-series/{series_id}", response={204: None})
def delete_invoice_series(request, series_id: int):
    tenant = current_tenant(request)
    s = get_object_or_404(InvoiceSeries, id=series_id, tenant=tenant)
    if s.is_default:
        raise HttpError(400, "Numatytosios serijos ištrinti negalima")
    if tenant.recurring_templates.filter(active=True, series=s.code).exists():
        raise HttpError(
            400, "Seriją naudoja aktyvūs pasikartojantys šablonai – pirma pakeiskite jų seriją"
        )
    s.delete()
    return Status(204, None)


# --- Invoices ---


@router.get("/invoices/next-number", response=dict)
def next_number_preview(request, year: int | None = None, series: str | None = None):
    """Numatomas kitas sąskaitos numeris (peržiūrai – nesunaudoja sekos)."""
    tenant = current_tenant(request)
    series = series or _default_series_code(tenant)
    year = year or date.today().year
    seq = DocumentSequence.objects.filter(
        tenant=tenant, kind="invoice", series=series, year=year
    ).first()
    n = (seq.last_number if seq else 0) + 1
    return {"full_number": f"{series}-{year}-{n:04d}", "series": series, "year": year}


@router.get("/invoices", response=list[InvoiceOut])
def list_invoices(request, status: str | None = None, client_id: int | None = None):
    qs = (
        Invoice.objects.filter(tenant=current_tenant(request))
        .select_related("client")
        .prefetch_related("lines", "payments")
    )
    if status:
        qs = qs.filter(status=status)
    if client_id:
        qs = qs.filter(client_id=client_id)
    return qs


@router.post("/invoices", response={201: InvoiceOut})
def create_invoice(request, data: InvoiceIn):
    tenant = current_tenant(request)
    client = get_client(tenant, data.client_id)
    if not data.lines:
        raise HttpError(400, "Sąskaita turi turėti bent vieną eilutę")
    with transaction.atomic():
        invoice = Invoice.objects.create(
            tenant=tenant,
            client=client,
            series=_default_series_code(tenant),
            due_date=data.due_date,
            notes=data.notes,
        )
        for i, line in enumerate(data.lines):
            invoice.lines.create(**line.model_dump(), order=i)
        invoice.recalc_total()
        invoice.save(update_fields=["total"])
    return Status(201, get_invoice(tenant, invoice.id))


@router.get("/invoices/{invoice_id}", response=InvoiceOut)
def get_invoice_view(request, invoice_id: int):
    return get_invoice(current_tenant(request), invoice_id)


def _chronology_conflict(
    tenant: Tenant,
    series: str,
    year: int,
    issue_date: date,
    number: int | None,
    exclude_id: int,
) -> Invoice | None:
    """Sąskaita, su kuria būtų pažeista numeracijos chronologija toje serijoje.

    number=None – naujas (suinteikiamas) numeris, didesnis už visus esamus.
    """
    others = Invoice.objects.filter(
        tenant=tenant,
        series=series,
        year=year,
        status__in=[
            Invoice.Status.ISSUED,
            Invoice.Status.PARTIALLY_PAID,
            Invoice.Status.PAID,
        ],
    ).exclude(pk=exclude_id)
    for o in others:
        if o.issue_date is None or o.issue_date == issue_date:
            continue
        if number is None:
            if o.issue_date > issue_date:
                return o
        elif o.number is not None and (o.issue_date < issue_date) == (o.number > number):
            return o
    return None


def _guard_chronology(
    tenant: Tenant,
    series: str,
    year: int,
    issue_date: date,
    number: int | None,
    exclude_id: int,
) -> None:
    other = _chronology_conflict(tenant, series, year, issue_date, number, exclude_id)
    if other is not None:
        raise HttpError(
            400,
            f"Numeracija su chronologija negali būti pažeista: {other.full_number} "
            f"išrašyta {other.issue_date}. Pakeiskite datą arba sąskaitos numerį/seriją.",
        )


@router.put("/invoices/{invoice_id}", response=InvoiceOut)
def update_invoice(request, invoice_id: int, data: InvoiceIn):
    tenant = current_tenant(request)
    invoice = get_invoice(tenant, invoice_id)
    if invoice.status == Invoice.Status.CANCELLED:
        raise HttpError(400, "Anuliuotos sąskaitos redaguoti negalima")
    if not data.lines:
        raise HttpError(400, "Sąskaita turi turėti bent vieną eilutę")
    if data.series is not None:
        _check_series(tenant, data.series)
    if invoice.status != Invoice.Status.DRAFT:
        eff_series = data.series if data.series is not None else invoice.series
        eff_date = data.issue_date or invoice.issue_date or date.today()
        eff_year = data.year or eff_date.year
        eff_number = data.number if data.number is not None else invoice.number
        _guard_chronology(tenant, eff_series, eff_year, eff_date, eff_number, invoice.id)
    with transaction.atomic():
        invoice.client = get_client(tenant, data.client_id)
        invoice.due_date = data.due_date
        invoice.notes = data.notes
        if data.series is not None:
            invoice.series = data.series  # serija – ir juodraščiui
        if invoice.status != Invoice.Status.DRAFT:
            # korekcijos išrašytai sąskaitai: data ir numeracija
            if data.issue_date is not None:
                invoice.issue_date = data.issue_date
                invoice.year = data.issue_date.year
            if data.year is not None:
                invoice.year = data.year
            if data.number is not None:
                invoice.number = data.number
        invoice.lines.all().delete()
        for i, line in enumerate(data.lines):
            invoice.lines.create(**line.model_dump(), order=i)
        invoice.recalc_total()
        invoice.recalc_status()
        try:
            invoice.save()
        except IntegrityError:
            raise HttpError(400, "Sąskaitos numeris jau užimtas") from None
    return get_invoice(tenant, invoice.id)


@router.post("/invoices/{invoice_id}/issue", response=InvoiceOut)
def issue_invoice_view(request, invoice_id: int, data: IssueIn):
    tenant = current_tenant(request)
    invoice = get_invoice(tenant, invoice_id)
    if invoice.status != Invoice.Status.DRAFT:
        raise HttpError(400, "Išrašyti galima tik juodraštį")
    if data.series:
        _check_series(tenant, data.series)
        invoice.series = data.series
    transfer = invoice.source_transfer
    if transfer is not None:
        issue_date = data.issue_date or source_issue_date(invoice, transfer.date)
        due_date: date | None = data.due_date or invoice.due_date or issue_date
    else:
        issue_date = data.issue_date or date.today()
        due_date = data.due_date
    _guard_chronology(tenant, invoice.series, issue_date.year, issue_date, None, invoice.id)
    with transaction.atomic():
        try:
            issue_invoice(invoice, issue_date, due_date)
        except ValueError as e:
            raise HttpError(400, str(e)) from e
        allocate_source(invoice)
    return get_invoice(tenant, invoice.id)


@router.post("/invoices/{invoice_id}/cancel", response=InvoiceOut)
def cancel_invoice(request, invoice_id: int):
    invoice = get_invoice(current_tenant(request), invoice_id)
    if invoice.status == Invoice.Status.CANCELLED:
        raise HttpError(400, "Sąskaita jau atšaukta")
    with transaction.atomic():
        transfer_ids = mirror_transfer_ids(invoice.payments.select_related("transfer"))
        invoice.payments.all().delete()  # anuliuojant – mokėjimai šalinami
        delete_mirror_transfers(transfer_ids)
        invoice.status = Invoice.Status.CANCELLED
        invoice.save(update_fields=["status", "updated_at"])
    return invoice


@router.post("/invoices/{invoice_id}/payments", response={201: PaymentOut})
def add_payment(request, invoice_id: int, data: PaymentIn):
    invoice = get_invoice(current_tenant(request), invoice_id)
    if invoice.status in (Invoice.Status.DRAFT, Invoice.Status.CANCELLED):
        raise HttpError(400, "Mokėjimai galimi tik išrašytai sąskaitai")
    payload = data.model_dump()
    if data.doc_type in (Payment.DocType.KPO, Payment.DocType.PPK) and not payload["doc_number"]:
        payload["doc_number"] = next_cash_doc_number(
            invoice.tenant, data.doc_type.value, data.paid_at.year
        )
    with transaction.atomic():
        payment = invoice.payments.create(**payload)
        payment.transfer = transfer_for_invoice_payment(payment)
        payment.save(update_fields=["transfer"])
        invoice.recalc_status()
        invoice.save(update_fields=["status", "updated_at"])
    return Status(201, payment)


def get_payment(tenant: Tenant, payment_id: int) -> Payment:
    return get_object_or_404(Payment, id=payment_id, invoice__tenant=tenant)


@router.put("/payments/{payment_id}", response=PaymentOut)
def update_payment(request, payment_id: int, data: PaymentIn):
    payment = get_payment(current_tenant(request), payment_id)
    invoice = payment.invoice
    if invoice.status == Invoice.Status.CANCELLED:
        raise HttpError(400, "Mokėjimai negalimi anuliuotai sąskaitai")
    payload = data.model_dump()
    with transaction.atomic():
        for key, value in payload.items():
            setattr(payment, key, value)
        payment.save()
        sync_document_payment(payment)
        invoice.recalc_status()
        invoice.save(update_fields=["status", "updated_at"])
    return payment


@router.delete("/payments/{payment_id}", response={204: None})
def delete_payment(request, payment_id: int):
    payment = get_payment(current_tenant(request), payment_id)
    invoice = payment.invoice
    with transaction.atomic():
        payment.delete()
        delete_mirror_transfers(mirror_transfer_ids([payment]))
        invoice.recalc_status()
        invoice.save(update_fields=["status", "updated_at"])
    return Status(204, None)


def parse_email_list(raw: str) -> list[str]:
    """„a@x.lt, b@y.lt; c@z.lt“ -> sąrašas; neteisingas adresas -> 400."""
    emails: list[str] = []
    for part in raw.replace(";", ",").split(","):
        addr = part.strip()
        if not addr:
            continue
        try:
            validate_email(addr)
        except ValidationError:
            raise HttpError(400, f"Neteisingas el. pašto adresas: {addr}") from None
        if addr.lower() not in (e.lower() for e in emails):
            emails.append(addr)
    return emails


@router.post("/invoices/{invoice_id}/send", response={200: dict, 400: dict})
def send_invoice(request, invoice_id: int, data: SendIn):
    from apps.mailer.services import queue_invoice_email  # lazy – circular

    invoice = get_invoice(current_tenant(request), invoice_id)
    if invoice.status == Invoice.Status.DRAFT:
        raise HttpError(400, "Pirmiausia išrašykite sąskaitą")
    recipient = data.to or invoice.client.email
    if not recipient:
        return Status(400, {"detail": "Nėra gavėjo el. pašto"})
    cc = parse_email_list(data.cc)
    if data.attach_certificate:
        profile = getattr(invoice.tenant, "profile", None)
        if profile is None or not profile.iv_certificate_pdf:
            raise HttpError(400, "Veiklos pažyma neįkelta (Nustatymai → Veiklos pažyma)")
    outbox = queue_invoice_email(
        invoice,
        recipient,
        data.subject,
        data.body,
        cc=cc,
        attach_certificate=data.attach_certificate,
    )
    return Status(200, {"detail": "Laiškas įtrauktas į eilę", "outbox_id": outbox.id})


@router.get("/invoices/{invoice_id}/pdf", response={200: None})
def invoice_pdf(request, invoice_id: int, with_cash_docs: bool = False):
    invoice = get_invoice(current_tenant(request), invoice_id)
    pdf = generate_invoice_pdf(invoice, with_cash_docs=with_cash_docs)
    response = HttpResponse(pdf, content_type="application/pdf")
    filename = invoice.full_number or f"juodrastis-{invoice.pk}"
    response["Content-Disposition"] = f'inline; filename="{filename}.pdf"'
    return response


@router.get("/payments/{payment_id}/cash-doc.pdf", response={200: None})
def cash_doc_pdf(request, payment_id: int):
    payment = get_object_or_404(Payment, id=payment_id, invoice__tenant=current_tenant(request))
    if payment.doc_type not in (Payment.DocType.KPO, Payment.DocType.PPK):
        raise HttpError(400, "Kasos dokumentas galimas tik KPO/PPK mokėjimams")
    pdf = generate_cash_doc_pdf(payment)
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = (
        f'inline; filename="{payment.doc_number or "kasos-dokumentas"}.pdf"'
    )
    return response


# --- Recurring templates ---


@router.get("/recurring", response=list[RecurringOut])
def list_recurring(request):
    return (
        RecurringTemplate.objects.filter(tenant=current_tenant(request))
        .select_related("client")
        .prefetch_related("lines")
    )


def _check_recurring_schedule(active: bool, next_run_date, end_date) -> None:
    if active and end_date and end_date < next_run_date:
        raise HttpError(400, "Pabaigos data negali būti ankstesnė už kitą vykdymą")


def _recurring_fields(tenant: Tenant, data: RecurringIn) -> dict:
    if not data.lines:
        raise HttpError(400, "Šablonas turi turėti bent vieną eilutę")
    if any(not line.description.strip() for line in data.lines):
        raise HttpError(400, "Kiekviena eilutė turi turėti aprašymą")
    email_to = data.email_to.strip()
    if email_to:
        try:
            validate_email(email_to)
        except ValidationError:
            if data.auto_send:
                raise HttpError(400, "Neteisingas gavėjo el. paštas") from None
            email_to = ""
    default_series = _default_series_code(tenant)
    series = data.series.strip() or default_series
    if series != default_series:
        _check_series(tenant, series)
    fields = data.model_dump(exclude={"client_id", "lines", "loaded_next_run_date"})
    fields.update(series=series, email_to=email_to)
    return fields


def _save_recurring_lines(tpl: RecurringTemplate, data: RecurringIn) -> None:
    tpl.lines.all().delete()
    for i, line in enumerate(data.lines):
        tpl.lines.create(**line.model_dump(), order=i)


@router.post("/recurring", response={201: RecurringOut})
def create_recurring(request, data: RecurringIn):
    tenant = current_tenant(request)
    client = get_client(tenant, data.client_id)
    fields = _recurring_fields(tenant, data)
    _check_recurring_schedule(data.active, data.next_run_date, data.end_date)
    with transaction.atomic():
        tpl = RecurringTemplate.objects.create(tenant=tenant, client=client, **fields)
        _save_recurring_lines(tpl, data)
    return Status(201, tpl)


@router.get("/recurring/{template_id}", response=RecurringOut)
def get_recurring(request, template_id: int):
    return get_object_or_404(RecurringTemplate, id=template_id, tenant=current_tenant(request))


@router.put("/recurring/{template_id}", response=RecurringOut)
def update_recurring(request, template_id: int, data: RecurringIn):
    tenant = current_tenant(request)
    tpl = get_object_or_404(RecurringTemplate, id=template_id, tenant=tenant)
    client = get_client(tenant, data.client_id)
    fields = _recurring_fields(tenant, data)
    if data.loaded_next_run_date and data.next_run_date == data.loaded_next_run_date:
        # Data nekeista formoje – neperrašome generatoriaus jau paslinktos datos.
        fields.pop("next_run_date")
    with transaction.atomic():
        tpl = RecurringTemplate.objects.select_for_update().get(id=tpl.id)
        _check_recurring_schedule(
            data.active, fields.get("next_run_date", tpl.next_run_date), data.end_date
        )
        tpl.client = client
        for key, value in fields.items():
            setattr(tpl, key, value)
        tpl.save()
        _save_recurring_lines(tpl, data)
    return tpl


@router.post("/recurring/{template_id}/active", response=RecurringOut)
def set_recurring_active(request, template_id: int, data: RecurringActiveIn):
    tpl = get_object_or_404(RecurringTemplate, id=template_id, tenant=current_tenant(request))
    _check_recurring_schedule(data.active, tpl.next_run_date, tpl.end_date)
    tpl.active = data.active
    tpl.save(update_fields=["active"])
    return tpl


@router.delete("/recurring/{template_id}", response={204: None})
def delete_recurring(request, template_id: int):
    get_object_or_404(RecurringTemplate, id=template_id, tenant=current_tenant(request)).delete()
    return Status(204, None)
