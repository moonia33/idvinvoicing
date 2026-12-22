from datetime import date

from ninja import Field, Schema

from apps.core.schema_types import EMAIL_MAX
from apps.tenancy.models import SellerProfile


class OtpRequestIn(Schema):
    email: str = Field(max_length=EMAIL_MAX)


class OtpVerifyIn(Schema):
    email: str = Field(max_length=EMAIL_MAX)
    code: str = Field(max_length=20)


class MemberOut(Schema):
    id: int
    user_id: int
    email: str
    name: str
    role: str


class MemberIn(Schema):
    email: str = Field(max_length=EMAIL_MAX)
    role: str = Field("member", max_length=20)


class MemberRoleIn(Schema):
    role: str = Field(max_length=20)


class TenantOut(Schema):
    id: int
    name: str
    role: str


class MeOut(Schema):
    id: int
    username: str
    email: str
    tenants: list[TenantOut]
    current_tenant_id: int | None


class TenantIn(Schema):
    name: str = Field(min_length=1, max_length=200)


class TenantSwitchIn(Schema):
    tenant_id: int


class ProfileIn(Schema):
    seller_name: str = Field(max_length=200)
    iv_certificate_no: str = Field("", max_length=50)
    evrk_code: str = Field("", max_length=10)
    evrk_name: str = Field("", max_length=300)
    personal_code: str = Field("", max_length=20)
    vat_code: str = Field("", max_length=20)
    address: str = Field("", max_length=300)
    bank_name: str = Field("", max_length=100)
    iban: str = Field("", max_length=34)
    email: str = Field("", max_length=EMAIL_MAX)
    phone: str = Field("", max_length=30)
    invoice_series: str = Field("SF", max_length=10)
    accounting_basis: SellerProfile.AccountingBasis = SellerProfile.AccountingBasis.CASH
    deductions_method: SellerProfile.DeductionsMethod = SellerProfile.DeductionsMethod.PCT30
    insured_elsewhere: bool = False
    pension_accrual: bool = False
    vsd_holiday: bool = False
    sodra_exempt: bool = False
    activity_start: date | None = None
    auto_invoice_mode: SellerProfile.AutoInvoiceMode = SellerProfile.AutoInvoiceMode.OFF


class ProfileOut(ProfileIn):
    logo: str = ""
    iv_certificate_pdf_name: str = ""
