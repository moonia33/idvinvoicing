import datetime as dt
from decimal import Decimal

from django.http import Http404
from ninja import Router
from ninja.errors import HttpError

from apps.ledger.models import LedgerEntry
from apps.taxes.models import TaxRule
from apps.taxes.payments import tax_candidates, tax_duplicates
from apps.taxes.schemas import (
    TaxBreakdownOut,
    TaxDuplicatesOut,
    TaxPaymentsOut,
    TaxRuleOut,
)
from apps.taxes.services import compute_taxes
from apps.tenancy.api import current_tenant

router = Router(tags=["taxes"])


@router.get("/taxes/rules", response=TaxRuleOut)
def tax_rules(request, year: int | None = None):
    qs = TaxRule.objects.filter(year__lte=year) if year else TaxRule.objects.all()
    rule = qs.order_by("-year").first()
    if rule is None:
        raise Http404("Mokesčių taisyklės nerastos")
    return rule


@router.get("/taxes/summary", response=TaxBreakdownOut)
def tax_summary(request, year: int, months: int | None = None, psd_paid_elsewhere: bool = False):
    return compute_taxes(current_tenant(request), year, months, psd_paid_elsewhere)


@router.get("/taxes/payments", response=TaxPaymentsOut)
def tax_payments(request, year: int):
    """Metų GPM/VSD/PSD įmokos ir dar nesusieti VMI / Sodros banko mokėjimai."""
    tenant = current_tenant(request)
    entries = (
        LedgerEntry.objects.filter(tenant=tenant, tax_year=year)
        .exclude(tax_kind="")
        .select_related("transfer")
        .order_by("paid_date", "id")
    )
    return {
        "entries": [
            {
                "id": e.id,
                "tax_kind": e.tax_kind,
                "tax_year": e.tax_year,
                "paid_date": e.paid_date,
                "amount_eur": e.amount_eur,
                "description": e.description,
                "transfer_id": t.id if (t := getattr(e, "transfer", None)) else None,
            }
            for e in entries
        ],
        "candidates": [
            {
                "transfer_id": t.id,
                "date": t.date,
                "amount": t.amount,
                "currency": t.currency,
                "counterparty_name": t.counterparty_name,
                "reference": t.reference,
                "tax_kind": hint["tax_kind"],
                "tax_year": hint["tax_year"],
            }
            for t, hint in tax_candidates(tenant)
        ],
    }


@router.get("/taxes/duplicates", response=TaxDuplicatesOut)
def tax_payment_duplicates(
    request,
    tax_kind: str,
    amount: Decimal,
    date: dt.date,
    exclude_entry_id: int | None = None,
    transfer_id: int | None = None,
):
    if tax_kind not in {"gpm", "vsd", "psd"}:
        raise HttpError(400, "Neteisinga mokesčio rūšis")
    return tax_duplicates(
        current_tenant(request),
        tax_kind,
        amount.quantize(Decimal("0.01")),
        date,
        exclude_entry_id=exclude_entry_id,
        exclude_transfer_id=transfer_id,
        unlinked_entries_only=transfer_id is not None,
    )
