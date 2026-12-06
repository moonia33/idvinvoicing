"""Sąskaitos iš gautų mokėjimų (pvz. avansinių pavedimų, kai sąskaita išrašoma vėliau)."""

import logging
from datetime import date

from django.db import IntegrityError, transaction
from django.db.models import Max
from ninja.errors import HttpError

from apps.invoicing.models import Counterparty, Invoice, Service
from apps.invoicing.services import default_series_code, issue_invoice
from apps.payments.models import MoneyTransfer
from apps.tenancy.models import SellerProfile

logger = logging.getLogger(__name__)

ISSUED = (Invoice.Status.ISSUED, Invoice.Status.PARTIALLY_PAID, Invoice.Status.PAID)


def active_source_invoice(transfer: MoneyTransfer) -> Invoice | None:
    return next(
        (i for i in transfer.source_invoices.all() if i.status != Invoice.Status.CANCELLED), None
    )


def can_invoice(transfer: MoneyTransfer) -> bool:
    """Gautas, nesudengtas ir dar neturintis sąskaitos mokėjimas."""
    return (
        transfer.direction == MoneyTransfer.Direction.IN
        and transfer.currency == "EUR"
        and not transfer.ignored
        and not transfer.ledger_entry_id
        and transfer.allocated_total == 0
        and active_source_invoice(transfer) is None
    )


def source_issue_date(invoice: Invoice, paid_at: date) -> date:
    """Mokėjimo data arba vėliausia jau išrašytos serijos sąskaitos data (avansas – iki jos)."""
    last = (
        Invoice.objects.filter(tenant=invoice.tenant, series=invoice.series, status__in=ISSUED)
        .exclude(pk=invoice.pk)
        .aggregate(m=Max("issue_date"))["m"]
    )
    return max(paid_at, last) if last else paid_at


def allocate_source(invoice: Invoice) -> None:
    """Išrašytą sąskaitą sudengia su mokėjimu, iš kurio ji sukurta."""
    from apps.payments.services import allocate

    transfer = invoice.source_transfer
    if transfer is None or transfer.ignored:
        return
    if transfer.ledger_entry_id:
        raise HttpError(400, "Mokėjimas jau įtrauktas į žurnalą – pašalinkite jį iš žurnalo")
    amount = min(transfer.unallocated, invoice.total)
    if amount > 0 and invoice.currency == transfer.currency:
        allocate(transfer, amount, invoice_id=invoice.id)


def create_from_transfer(
    transfer: MoneyTransfer,
    *,
    client: Counterparty | None = None,
    service: Service | None = None,
    issue: bool = False,
) -> Invoice:
    from apps.payments.matching import remember_counterparty

    if not can_invoice(transfer):
        raise HttpError(400, "Šiam mokėjimui sąskaitos sukurti negalima")
    client = client or transfer.counterparty
    if client is None:
        raise HttpError(400, "Nurodykite klientą")
    service = service or client.default_service
    if service is None:
        raise HttpError(400, "Nurodykite paslaugą arba kliento numatytąją paslaugą")
    tenant = transfer.tenant
    with transaction.atomic():
        invoice = Invoice.objects.create(
            tenant=tenant,
            client=client,
            series=default_series_code(tenant),
            currency=transfer.currency,
            source_transfer=transfer,
            notes=f"Apmokėta {transfer.date:%Y-%m-%d}.",
        )
        invoice.lines.create(
            description=service.name,
            quantity=1,
            unit=service.unit,
            unit_price=transfer.amount,
            order=0,
        )
        invoice.recalc_total()
        invoice.save(update_fields=["total"])
        remember_counterparty(transfer, client)
        if issue:
            issue_date = source_issue_date(invoice, transfer.date)
            issue_invoice(invoice, issue_date, issue_date)
            allocate_source(invoice)
    return invoice


def auto_invoice(tenant, transfers: list[MoneyTransfer]) -> int:
    """Importuojant: sąskaitos klientams, kuriems nurodyta numatytoji paslauga."""
    profile = getattr(tenant, "profile", None)
    mode = profile.auto_invoice_mode if profile else SellerProfile.AutoInvoiceMode.OFF
    if mode == SellerProfile.AutoInvoiceMode.OFF:
        return 0
    count = 0
    for t in sorted(transfers, key=lambda t: (t.date, t.pk)):
        client = t.counterparty
        if client is None or not client.is_client or client.default_service_id is None:
            continue
        if not can_invoice(t):
            continue
        try:
            with transaction.atomic():
                create_from_transfer(t, issue=mode == SellerProfile.AutoInvoiceMode.ISSUE)
        except (HttpError, IntegrityError, ValueError):
            logger.warning("Nepavyko sukurti sąskaitos iš mokėjimo %s", t.pk, exc_info=True)
            continue
        count += 1
    return count
