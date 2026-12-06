"""Valstybės institucijos – mokesčių įmokų gavėjos (kiekvienoje veikloje po vieną)."""

from apps.invoicing.models import Counterparty
from apps.tenancy.models import Tenant

INSTITUTIONS: dict[str, tuple[str, str]] = {
    Counterparty.Institution.VMI: (
        "Valstybinė mokesčių inspekcija prie Lietuvos Respublikos finansų ministerijos",
        "188659752",
    ),
    Counterparty.Institution.SODRA: (
        "Valstybinio socialinio draudimo fondo valdyba prie Socialinės apsaugos ir darbo"
        " ministerijos",
        "191630223",
    ),
}

TAX_INSTITUTION = {
    "gpm": Counterparty.Institution.VMI,
    "vsd": Counterparty.Institution.SODRA,
    "psd": Counterparty.Institution.SODRA,
}


def institution(tenant: Tenant, key: str) -> Counterparty:
    name, code = INSTITUTIONS[key]
    cp = Counterparty.objects.filter(tenant=tenant, institution=key).first()
    if cp is not None:
        return cp
    cp = (
        Counterparty.objects.filter(tenant=tenant, code=code, institution="").order_by("id").first()
    )
    if cp is not None:
        cp.institution = key
        cp.save(update_fields=["institution"])
        return cp
    cp, _ = Counterparty.objects.get_or_create(
        tenant=tenant,
        institution=key,
        defaults={"name": name, "code": code, "is_client": False, "is_supplier": False},
    )
    return cp


def ensure_institutions(tenant: Tenant) -> None:
    for key in INSTITUTIONS:
        institution(tenant, key)


def tax_institution(tenant: Tenant, tax_kind: str) -> Counterparty | None:
    key = TAX_INSTITUTION.get(tax_kind)
    return institution(tenant, key) if key else None
