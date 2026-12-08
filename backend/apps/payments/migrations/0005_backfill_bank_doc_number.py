from django.db import migrations


def bank_doc_number(external_id: str) -> str:
    """Operacijos ID (TxId, jei nėra – AcctSvcrRef) iš importo `external_id`.

    Raktai su techninėmis priesagomis (`/N`, `#N`) ar maiša praleidžiami – numeris neatspėjamas."""
    if not external_id or external_id.startswith("h:") or "~" in external_id:
        return ""
    last = external_id.split("|")[-1]
    if "/" in last or "#" in last:
        return ""
    return last.split("\\", 1)[0].strip()[:40]


def backfill(apps, schema_editor):
    MoneyTransfer = apps.get_model("payments", "MoneyTransfer")
    Payment = apps.get_model("invoicing", "Payment")
    PurchasePayment = apps.get_model("purchases", "PurchasePayment")
    qs = MoneyTransfer.objects.filter(source="import", doc_number="", doc_type="")
    for t in qs.iterator():
        number = bank_doc_number(t.external_id)
        if not number:
            continue
        t.doc_number = number
        t.save(update_fields=["doc_number"])
        Payment.objects.filter(transfer=t, doc_number="").update(doc_number=number)
        PurchasePayment.objects.filter(transfer=t, doc_number="").update(doc_number=number)


class Migration(migrations.Migration):
    dependencies = [
        ("payments", "0004_moneytransfer_bank_code_moneytransfer_ledger_entry"),
        ("invoicing", "0013_institutions"),
        ("purchases", "0005_alter_purchasepayment_doc_type"),
    ]

    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
