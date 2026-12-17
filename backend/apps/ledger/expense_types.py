"""Išlaidų rūšys – žurnalo išlaidų stulpeliai (taikant faktines išlaidas).

Pradinis sąrašas – pagal VMI tipinių leidžiamų atskaitymų sąrašą (KM0537) ir žurnalo pavyzdį.
"""

from apps.invoicing.models import Counterparty
from apps.ledger.models import Category
from apps.tenancy.models import Tenant

# (pavadinimas, mokesčio įmokų rūšis)
DEFAULT_EXPENSE_TYPES: list[tuple[str, str]] = [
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


def ensure_expense_types(tenant: Tenant) -> None:
    """Naujai veiklai sukuria pradinį išlaidų rūšių sąrašą (jei rūšių dar nėra)."""
    if Category.objects.filter(tenant=tenant, kind=Category.Kind.EXPENSE).exists():
        return
    Category.objects.bulk_create(
        Category(tenant=tenant, kind=Category.Kind.EXPENSE, name=name, position=i, tax_kind=tax)
        for i, (name, tax) in enumerate(DEFAULT_EXPENSE_TYPES, start=1)
    )


def default_expense_type(
    tenant: Tenant, tax_kind: str = "", contact: Counterparty | None = None
) -> Category | None:
    """Numatytoji rūšis: mokesčio įmokai – jos rūšis, kitaip – kontragento numatytoji."""
    if tax_kind:
        return Category.objects.filter(
            tenant=tenant, kind=Category.Kind.EXPENSE, tax_kind=tax_kind
        ).first()
    if contact is not None and contact.default_category_id:
        return contact.default_category
    return None
