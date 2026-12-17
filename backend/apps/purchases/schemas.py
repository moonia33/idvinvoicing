from datetime import date
from decimal import Decimal

from ninja import Field, Schema

from apps.core.schema_types import Money, Quantity, Rate
from apps.invoicing.schemas import ContactOut
from apps.purchases.models import Purchase, PurchasePayment


class PurchaseLineIn(Schema):
    description: str = Field(max_length=500)
    quantity: Quantity = Decimal("1")
    unit: str = Field("vnt.", max_length=20)
    unit_price: Money


class PurchaseLineOut(PurchaseLineIn):
    id: int
    total: Decimal


class PurchaseIn(Schema):
    supplier_id: int
    doc_type: Purchase.DocType = Purchase.DocType.SF
    doc_number: str = Field("", max_length=60)
    document_date: date
    due_date: date | None = None
    currency: Purchase.Currency = Purchase.Currency.EUR
    exchange_rate: Rate = Decimal("1")
    category_id: int | None = None
    deductible: bool = True
    notes: str = ""
    paid_now: bool = False  # kuriant – iškart registruoti pilną mokėjimą
    paid_method: PurchasePayment.Method | None = None  # None -> pagal doc_type
    paid_doc_number: str = Field("", max_length=40)
    lines: list[PurchaseLineIn]


class PurchasePaymentIn(Schema):
    amount_original: Money
    exchange_rate: Rate | None = None  # None -> pirkinio kursas
    paid_at: date
    method: PurchasePayment.Method = PurchasePayment.Method.BANK
    doc_type: PurchasePayment.DocType = PurchasePayment.DocType.NONE
    doc_number: str = Field("", max_length=40)
    note: str = Field("", max_length=200)


class PurchasePaymentOut(Schema):
    id: int
    amount_original: Decimal
    exchange_rate: Decimal
    amount_eur: Decimal
    paid_at: date
    method: PurchasePayment.Method
    doc_type: PurchasePayment.DocType
    doc_number: str
    note: str


class PurchaseOut(Schema):
    id: int
    supplier: ContactOut
    doc_type: Purchase.DocType
    doc_number: str
    document_date: date
    due_date: date | None
    currency: str
    exchange_rate: Decimal
    status: Purchase.Status
    category_id: int | None
    deductible: bool
    notes: str
    total: Decimal
    total_eur: Decimal
    paid_total: Decimal
    lines: list[PurchaseLineOut]
    payments: list[PurchasePaymentOut]
