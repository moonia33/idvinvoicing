from datetime import date

from ninja import Field, Schema

from apps.tenancy.models import SellerProfile


class OtpRequestIn(Schema):
    email: str


class OtpVerifyIn(Schema):
    email: str
    code: str


class MemberOut(Schema):
    id: int
    user_id: int
    email: str
    name: str
    role: str


class MemberIn(Schema):
    email: str
    role: str = "member"


class MemberRoleIn(Schema):
    role: str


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
    name: str


class TenantSwitchIn(Schema):
    tenant_id: int


class ProfileIn(Schema):
    seller_name: str
    iv_certificate_no: str = Field("", max_length=50)
    evrk_code: str = Field("", max_length=10)
    evrk_name: str = Field("", max_length=300)
    personal_code: str = ""
    vat_code: str = ""
    address: str = ""
    bank_name: str = ""
    iban: str = ""
    email: str = ""
    phone: str = ""
    invoice_series: str = "SF"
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
