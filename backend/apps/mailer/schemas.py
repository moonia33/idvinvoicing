from ninja import Field, Schema

from apps.core.schema_types import EMAIL_MAX
from apps.mailer.models import EmailOutbox


class SmtpIn(Schema):
    host: str = Field("", max_length=200)
    port: int = Field(587, ge=1, le=65535)
    username: str = Field("", max_length=200)
    password: str = Field("", max_length=200)
    use_tls: bool = True
    use_ssl: bool = False
    from_email: str = Field("", max_length=EMAIL_MAX)
    from_name: str = Field("", max_length=200)


class SmtpOut(Schema):
    host: str
    port: int
    username: str
    use_tls: bool
    use_ssl: bool
    from_email: str
    from_name: str
    is_configured: bool


class OutboxOut(Schema):
    id: int
    invoice_id: int | None
    to_email: str
    subject: str
    status: EmailOutbox.Status
    attempts: int
    error: str
    created_at: str
    sent_at: str | None
