"""API klaidų atsakymai: validacijos ir DB klaidos grąžinamos kaip aiškus pranešimas, ne 500."""

import logging
from decimal import InvalidOperation

from django.db import DataError, IntegrityError
from ninja import NinjaAPI
from ninja.errors import ValidationError

logger = logging.getLogger(__name__)

FIELD_LABELS = {
    "name": "Pavadinimas",
    "seller_name": "Pavadinimas",
    "code": "Kodas",
    "vat_code": "PVM kodas",
    "personal_code": "Asmens kodas",
    "email": "El. paštas",
    "email_to": "El. paštas",
    "from_email": "Siuntėjo el. paštas",
    "from_name": "Siuntėjo vardas",
    "address": "Adresas",
    "iban": "IBAN",
    "counterparty_iban": "IBAN",
    "bank_name": "Bankas",
    "phone": "Telefonas",
    "unit": "Vienetas",
    "unit_price": "Kaina",
    "quantity": "Kiekis",
    "description": "Aprašymas",
    "notes": "Pastabos",
    "note": "Pastaba",
    "doc_number": "Dokumento nr.",
    "paid_doc_number": "Mokėjimo dokumento nr.",
    "series": "Serija",
    "invoice_series": "Serija",
    "counterparty": "Kontragentas",
    "counterparty_name": "Kontragentas",
    "reference": "Paskirtis",
    "amount": "Suma",
    "amount_original": "Suma",
    "exchange_rate": "Kursas",
    "iv_certificate_no": "IV pažymos nr.",
    "evrk_code": "EVRK kodas",
    "evrk_name": "Veiklos pavadinimas",
    "host": "SMTP serveris",
    "username": "Vartotojo vardas",
    "password": "Slaptažodis",
    "subject": "Tema",
    "body": "Tekstas",
    "due_days": "Apmokėjimo terminas",
}


def _label(loc: tuple | list) -> str:
    for part in reversed(loc):
        if isinstance(part, str) and part not in ("body", "payload", "data", "query", "path"):
            return FIELD_LABELS.get(part, part)
    return "Laukas"


def _message(err: dict) -> str:
    label = _label(err.get("loc", ()))
    kind = err.get("type", "")
    ctx = err.get("ctx") or {}
    if kind == "string_too_long":
        return f"{label}: per ilgas (daugiausia {ctx.get('max_length')} simb.)"
    if kind in ("string_too_short", "missing"):
        return f"{label}: privalomas laukas"
    if kind in ("less_than", "less_than_equal", "decimal_max_digits", "decimal_whole_digits"):
        return f"{label}: per didelė reikšmė"
    if kind in ("greater_than", "greater_than_equal"):
        return f"{label}: per maža reikšmė"
    return f"{label}: neteisinga reikšmė"


def register_error_handlers(api: NinjaAPI) -> None:
    @api.exception_handler(ValidationError)
    def validation_error(request, exc: ValidationError):
        detail = "; ".join(dict.fromkeys(_message(e) for e in exc.errors)) or "Neteisingi duomenys"
        return api.create_response(request, {"detail": detail, "errors": exc.errors}, status=422)

    @api.exception_handler(DataError)
    @api.exception_handler(InvalidOperation)
    def data_error(request, exc: Exception):
        logger.warning("%s %s %s", type(exc).__name__, request.method, request.path, exc_info=exc)
        return api.create_response(
            request,
            {"detail": "Per ilga arba per didelė reikšmė. Patikrinkite įvestus duomenis."},
            status=400,
        )

    @api.exception_handler(IntegrityError)
    def integrity_error(request, exc: IntegrityError):
        logger.warning("IntegrityError %s %s", request.method, request.path, exc_info=exc)
        return api.create_response(
            request,
            {"detail": "Išsaugoti nepavyko: toks įrašas jau yra arba susiję duomenys neteisingi."},
            status=409,
        )
