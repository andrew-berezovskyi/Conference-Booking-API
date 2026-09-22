from dataclasses import asdict, dataclass
from datetime import datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP

from .errors import ValidationError


@dataclass(frozen=True)
class PriceSegment:
    starts_at: str
    ends_at: str
    minutes: int
    tariff: str
    multiplier: str
    cost: float


class PricingService:
    """Calculates room rent minute-by-minute using non-overlapping tariff bands."""

    def calculate(self, starts_at: datetime, ends_at: datetime, hourly_rate_kop: int) -> tuple[int, list[dict]]:
        if ends_at <= starts_at:
            raise ValidationError("ends_at має бути пізніше за starts_at")
        if any(value.second or value.microsecond for value in (starts_at, ends_at)):
            raise ValidationError("Час має бути вказаний із точністю до хвилини")
        if starts_at.date() != ends_at.date():
            raise ValidationError("Бронювання має починатися і завершуватися в один день")
        if starts_at.time() < time(6) or ends_at.time() > time(23):
            raise ValidationError("Бронювання доступне лише з 06:00 до 23:00")
        if (ends_at - starts_at) > timedelta(hours=17):
            raise ValidationError("Завелика тривалість бронювання")

        boundaries = [time(6), time(9), time(12), time(14), time(18), time(23)]
        points = [starts_at]
        for boundary in boundaries:
            point = datetime.combine(starts_at.date(), boundary, starts_at.tzinfo)
            if starts_at < point < ends_at:
                points.append(point)
        points.append(ends_at)

        total = 0
        segments = []
        for left, right in zip(points, points[1:]):
            multiplier, tariff = self._tariff(left.time())
            minutes = int((right - left).total_seconds() // 60)
            raw = Decimal(hourly_rate_kop) * Decimal(minutes) / Decimal(60) * multiplier
            cost = int(raw.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            total += cost
            segments.append(asdict(PriceSegment(
                left.isoformat(), right.isoformat(), minutes, tariff, str(multiplier), cost / 100
            )))
        return total, segments

    @staticmethod
    def _tariff(at: time) -> tuple[Decimal, str]:
        if time(6) <= at < time(9):
            return Decimal("0.90"), "morning_discount_10"
        if time(12) <= at < time(14):
            return Decimal("1.15"), "peak_markup_15"
        if time(18) <= at < time(23):
            return Decimal("0.80"), "evening_discount_20"
        return Decimal("1.00"), "standard"
