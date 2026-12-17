from django.db import migrations

# Pradinis sąrašas migracijos metu (kopija – vėlesni apps.ledger.expense_types pakeitimai jos nekeičia).
TYPES = [
    ("Prekių, medžiagų, žaliavų, detalių įsigijimas ir pristatymas", ""),
    ("Veiklai naudojamų patalpų įrengimas / remontas", ""),
    ("Patalpų nuoma, nuomos GPM, komunaliniai mokesčiai", ""),
    ("Privalomojo sveikatos draudimo (PSD) įmokos", "psd"),
    ("Valstybinio socialinio draudimo (VSD) įmokos", "vsd"),
    ("Reklamos ir reprezentacinės išlaidos", ""),
    ("Trumpalaikis turtas (įrankiai, įranga)", ""),
    ("Ilgalaikio turto nusidėvėjimas", ""),
    ("Turto eksploatavimas ir remontas", ""),
    ("Degalai ir transportas", ""),
    ("Telefono ir ryšio paslaugos", ""),
    ("Kompiuterinės programos ir internetas", ""),
    ("Darbuotojų darbo užmokestis", ""),
    ("Komandiruotės", ""),
    ("Palūkanos", ""),
    ("Banko mokesčiai", ""),
    ("Kitos išlaidos", ""),
]


def seed(apps, schema_editor):
    Tenant = apps.get_model("tenancy", "Tenant")
    Category = apps.get_model("ledger", "Category")
    LedgerEntry = apps.get_model("ledger", "LedgerEntry")
    for tenant in Tenant.objects.all():
        existing = Category.objects.filter(tenant=tenant, kind="expense")
        if not existing.exists():
            for i, (name, tax) in enumerate(TYPES, start=1):
                Category.objects.create(
                    tenant=tenant, kind="expense", name=name, position=i, tax_kind=tax
                )
        else:
            position = existing.count()
            for name, tax in TYPES:
                if not tax or existing.filter(tax_kind=tax).exists():
                    continue
                if existing.filter(name=name).update(tax_kind=tax):
                    continue
                position += 1
                Category.objects.create(
                    tenant=tenant, kind="expense", name=name, position=position, tax_kind=tax
                )
        for tax in ("psd", "vsd"):
            cat = Category.objects.filter(tenant=tenant, kind="expense", tax_kind=tax).first()
            if cat is not None:
                LedgerEntry.objects.filter(
                    tenant=tenant, kind="expense", tax_kind=tax, category__isnull=True
                ).update(category=cat)


class Migration(migrations.Migration):
    dependencies = [
        ("ledger", "0004_category_position_tax_kind"),
        ("tenancy", "0011_auto_invoice_mode"),
    ]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
