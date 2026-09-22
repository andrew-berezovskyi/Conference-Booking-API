from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re

from .errors import ValidationError


EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def required_text(value, field: str, max_length: int = 120) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"Поле '{field}' є обов'язковим")
    value = value.strip()
    if len(value) > max_length:
        raise ValidationError(f"Поле '{field}' задовге")
    return value


def positive_int(value, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValidationError(f"Поле '{field}' має бути додатним цілим числом")
    return value


def money_to_kop(value, field: str) -> int:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise ValidationError(f"Поле '{field}' має містити суму") from None
    if amount < 0 or amount > Decimal("10000000"):
        raise ValidationError(f"Поле '{field}' має бути від 0 до 10000000")
    return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def parse_datetime(value, field: str) -> datetime:
    if not isinstance(value, str):
        raise ValidationError(f"Поле '{field}' має бути ISO 8601 датою")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValidationError(f"Поле '{field}' має бути ISO 8601 датою") from None
    if result.tzinfo is None:
        raise ValidationError(f"Поле '{field}' повинно містити часовий пояс")
    return result


def email(value) -> str:
    result = required_text(value, "customer_email", 254).lower()
    if not EMAIL.match(result):
        raise ValidationError("Некоректний customer_email")
    return result
