"""Mokesčių įmokos: banko mokėjimų atpažinimas ir dublikatų paieška tą patį mėnesį."""

from datetime import date
from decimal import Decimal

from apps.ledger.models import LedgerEntry
from apps.payments.matching import ledger_hint
from apps.payments.models import MoneyTransfer
from apps.tenancy.models import Tenant


def transfer_tax_kind(transfer: MoneyTransfer) -> str:
    hint = ledger_hint(transfer)
    return hint["tax_kind"] if hint else ""


def tax_candidates(tenant: Tenant) -> list[tuple[MoneyTransfer, dict]]:
    """Nesusieti išeinantys mokėjimai, atpažinti kaip VMI / Sodros įmokos."""
    qs = (
        MoneyTransfer.objects.filter(
            tenant=tenant,
            direction=MoneyTransfer.Direction.OUT,
            ignored=False,
            ledger_entry__isnull=True,
        )
        .select_related("counterparty")
        .prefetch_related("invoice_allocations", "purchase_allocations")
        .order_by("-date", "-id")
    )
    result = []
    for t in qs:
        hint = ledger_hint(t)
        if hint and hint["tax_kind"]:
            result.append((t, hint))
    return result


def tax_duplicates(
    tenant: Tenant,
    tax_kind: str,
    amount: Decimal,
    paid: date,
    *,
    exclude_entry_id: int | None = None,
    exclude_transfer_id: int | None = None,
    unlinked_entries_only: bool = False,
) -> dict:
    """Ta pati suma tą patį mokėjimo mėnesį – įmokos paprastai mokamos kartą per mėnesį."""
    entries = LedgerEntry.objects.filter(
        tenant=tenant,
        tax_kind=tax_kind,
        paid_date__year=paid.year,
        paid_date__month=paid.month,
        amount_eur=amount,
    ).select_related("transfer")
    if exclude_entry_id:
        entries = entries.exclude(pk=exclude_entry_id)
    if unlinked_entries_only:
        entries = entries.filter(transfer__isnull=True)
    transfers = [
        t
        for t, hint in tax_candidates(tenant)
        if hint["tax_kind"] == tax_kind
        and t.date.year == paid.year
        and t.date.month == paid.month
        and t.currency == MoneyTransfer.Currency.EUR
        and t.amount == amount
        and t.pk != exclude_transfer_id
    ]
    return {
        "entries": [
            {
                "id": e.id,
                "date": e.paid_date,
                "amount": e.amount_eur,
                "linked": getattr(e, "transfer", None) is not None,
            }
            for e in entries
        ],
        "transfers": [{"id": t.id, "date": t.date, "amount": t.amount} for t in transfers],
    }


def duplicate_message(kind: str, dup: dict) -> str:
    parts = [f"žurnale {e['date']} {e['amount']} €" for e in dup["entries"]]
    parts += [f"nesusietas banko mokėjimas {t['date']} {t['amount']} €" for t in dup["transfers"]]
    return (
        f"Šį mėnesį jau yra tokia pati {kind.upper()} įmoka ({'; '.join(parts)}). "
        "Susiekite banko mokėjimą arba patvirtinkite, kad tai kita įmoka."
    )
