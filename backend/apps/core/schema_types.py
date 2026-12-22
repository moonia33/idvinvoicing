"""Bendri API įvesties tipai pagal DB laukų ribas (kad per didelė reikšmė būtų 422, ne 500)."""

from decimal import Decimal
from typing import Annotated

from ninja import Field

Money = Annotated[Decimal, Field(ge=Decimal("-9999999999.99"), le=Decimal("9999999999.99"))]
Quantity = Annotated[Decimal, Field(ge=Decimal("-9999999.999"), le=Decimal("9999999.999"))]
Rate = Annotated[Decimal, Field(ge=Decimal("-999999.999999"), le=Decimal("999999.999999"))]
PositiveInt = Annotated[int, Field(ge=0, le=2147483647)]
EMAIL_MAX = 254
