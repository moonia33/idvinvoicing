from datetime import date
from decimal import Decimal

from ninja import Field, Schema

from apps.core.schema_types import EMAIL_MAX, Money, PositiveInt, Quantity
from apps.invoicing.models import Invoice, Payment, RecurringTemplate


class ContactIn(Schema):
    name: str = Field(max_length=200)
    code: str = Field("", max_length=50)
    vat_code: str = Field("", max_length=50)
    email: str = Field("", max_length=EMAIL_MAX)
    address: str = Field("", max_length=300)
    is_client: bool = False
    is_supplier: bool = False
    default_service_id: int | None = None
    default_category_id: int | None = None


class ContactOut(ContactIn):
    id: int
    institution: str = ""


class ServiceIn(Schema):
    code: str = Field("", max_length=50)
    name: str = Field(max_length=200)
    category_id: int | None = None
    unit: str = Field("vnt.", max_length=20)
    unit_price: Money
    is_sale: bool = True
    is_purchase: bool = False
    active: bool = True


class ServiceOut(ServiceIn):
    id: int


class InvoiceLineIn(Schema):
    description: str = Field(max_length=500)
    quantity: Quantity = Decimal("1")
    unit: str = Field("vnt.", max_length=20)
    unit_price: Money


class InvoiceLineOut(InvoiceLineIn):
    id: int
    total: Decimal


class InvoiceIn(Schema):
    client_id: int
    due_date: date | None = None
    notes: str = ""
    lines: list[InvoiceLineIn]
    # Korekcijos išrašytai sąskaitai (klaidų taisymas)
    issue_date: date | None = None
    series: str | None = Field(None, max_length=10)
    year: PositiveInt | None = None
    number: PositiveInt | None = None


class PaymentIn(Schema):
    amount: Money
    paid_at: date
    method: Payment.Method = Payment.Method.BANK
    doc_type: Payment.DocType = Payment.DocType.NONE
    doc_number: str = Field("", max_length=40)
    note: str = Field("", max_length=200)


class PaymentOut(PaymentIn):
    id: int


class IssueIn(Schema):
    issue_date: date | None = None
    due_date: date | None = None
    series: str | None = Field(None, max_length=10)


class InvoiceSeriesIn(Schema):
    code: str = Field(min_length=1, max_length=10)


class InvoiceSeriesOut(Schema):
    id: int
    code: str
    is_default: bool


class InvoiceOut(Schema):
    id: int
    client: ContactOut
    series: str
    year: int | None
    number: int | None
    full_number: str | None
    issue_date: date | None
    due_date: date | None
    currency: str
    status: Invoice.Status
    notes: str
    total: Decimal
    paid_total: Decimal
    lines: list[InvoiceLineOut]
    payments: list[PaymentOut]


class SendIn(Schema):
    to: str | None = Field(None, max_length=EMAIL_MAX)
    subject: str | None = Field(None, max_length=300)
    body: str = ""
    cc: str = Field("", max_length=1000)
    attach_certificate: bool = False


class RecurringIn(Schema):
    client_id: int
    series: str = Field("", max_length=10)
    frequency: RecurringTemplate.Frequency
    next_run_date: date
    end_date: date | None = None
    due_days: int = Field(14, ge=0, le=365)
    active: bool = True
    auto_send: bool = False
    email_to: str = Field("", max_length=EMAIL_MAX)
    notes: str = ""
    lines: list[InvoiceLineIn]
    loaded_next_run_date: date | None = None


class RecurringActiveIn(Schema):
    active: bool


class RecurringOut(Schema):
    id: int
    client: ContactOut
    series: str
    frequency: RecurringTemplate.Frequency
    next_run_date: date
    end_date: date | None
    due_days: int
    active: bool
    auto_send: bool
    email_to: str
    notes: str
    total: Decimal
    lines: list[InvoiceLineOut]
