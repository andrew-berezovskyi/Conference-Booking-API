from datetime import datetime
from unittest import TestCase

from app.errors import ValidationError
from app.pricing import PricingService


class PricingTests(TestCase):
    def setUp(self):
        self.pricing = PricingService()

    def test_splits_standard_and_peak_hours(self):
        start = datetime.fromisoformat("2026-10-01T10:00:00+03:00")
        end = datetime.fromisoformat("2026-10-01T14:00:00+03:00")
        total, segments = self.pricing.calculate(start, end, 200_000)
        self.assertEqual(860_000, total)  # 2h * 2000 + 2h * 2000 * 1.15
        self.assertEqual(["standard", "peak_markup_15"], [x["tariff"] for x in segments])

    def test_morning_discount_uses_minutes(self):
        start = datetime.fromisoformat("2026-10-01T07:30:00+03:00")
        end = datetime.fromisoformat("2026-10-01T08:00:00+03:00")
        total, _ = self.pricing.calculate(start, end, 200_000)
        self.assertEqual(90_000, total)

    def test_rejects_cross_day_booking(self):
        with self.assertRaises(ValidationError):
            self.pricing.calculate(datetime.fromisoformat("2026-10-01T22:00:00+03:00"),
                                   datetime.fromisoformat("2026-10-02T07:00:00+03:00"), 200_000)
