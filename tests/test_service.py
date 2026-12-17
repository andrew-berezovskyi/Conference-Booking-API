from datetime import UTC, datetime, timedelta
from unittest import TestCase

from app.database import Database
from app.errors import ConflictError
from app.repository import Repository
from app.service import ConferenceService


class ServiceTests(TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.db.initialize()
        self.service = ConferenceService(Repository(self.db))
        self.booking_date = (datetime.now(UTC).date() + timedelta(days=2)).isoformat()

    def test_initial_rooms_are_seeded(self):
        self.assertEqual(3, len(self.service.repository.list_rooms()))

    def test_booking_has_services_and_calculated_price(self):
        booking = self.service.create_booking({
            "room_id": 1, "customer_name": "Тестовий клієнт", "customer_email": "test@example.com",
            "starts_at": f"{self.booking_date}T10:00:00+03:00", "ends_at": f"{self.booking_date}T11:00:00+03:00",
            "service_ids": [1, 2],
        })
        self.assertEqual(2800, booking["total_cost"])
        self.assertEqual("UAH", booking["currency"])

    def test_overlapping_booking_is_rejected(self):
        base = {"room_id": 1, "customer_name": "Client", "customer_email": "a@b.com", "service_ids": []}
        self.service.create_booking({**base, "starts_at": f"{self.booking_date}T10:00:00+03:00", "ends_at": f"{self.booking_date}T12:00:00+03:00"})
        with self.assertRaises(ConflictError):
            self.service.create_booking({**base, "starts_at": f"{self.booking_date}T11:00:00+03:00", "ends_at": f"{self.booking_date}T13:00:00+03:00"})

    def test_adjacent_booking_is_allowed(self):
        base = {"room_id": 1, "customer_name": "Client", "customer_email": "a@b.com", "service_ids": []}
        self.service.create_booking({**base, "starts_at": f"{self.booking_date}T10:00:00+03:00", "ends_at": f"{self.booking_date}T11:00:00+03:00"})
        second = self.service.create_booking({**base, "starts_at": f"{self.booking_date}T11:00:00+03:00", "ends_at": f"{self.booking_date}T12:00:00+03:00"})
        self.assertEqual(2, second["id"])
