from datetime import datetime, timedelta, timezone

from .errors import ValidationError
from .pricing import PricingService
from .repository import Repository
from .validation import email, money_to_kop, parse_datetime, positive_int, required_text


class ConferenceService:
    def __init__(self, repository: Repository):
        self.repository = repository
        self.pricing = PricingService()

    @staticmethod
    def _services(value) -> list[dict]:
        if not isinstance(value, list):
            raise ValidationError("services має бути списком")
        result = []
        names = set()
        for item in value:
            if not isinstance(item, dict):
                raise ValidationError("Кожна послуга має бути об'єктом")
            name = required_text(item.get("name"), "service.name", 80)
            if name.casefold() in names:
                raise ValidationError("Назви послуг не повинні повторюватися")
            names.add(name.casefold())
            result.append({"name": name, "price_kop": money_to_kop(item.get("price"), "service.price")})
        return result

    def create_room(self, data: dict) -> dict:
        return self.repository.create_room(
            required_text(data.get("name"), "name"), positive_int(data.get("capacity"), "capacity"),
            money_to_kop(data.get("hourly_rate"), "hourly_rate"), self._services(data.get("services", [])))

    def update_room(self, room_id: int, data: dict) -> dict:
        allowed = {"name", "capacity", "hourly_rate", "services"}
        if not data or any(key not in allowed for key in data):
            raise ValidationError("Немає допустимих полів для оновлення")
        changes = {}
        if "name" in data: changes["name"] = required_text(data["name"], "name")
        if "capacity" in data: changes["capacity"] = positive_int(data["capacity"], "capacity")
        if "hourly_rate" in data: changes["hourly_rate_kop"] = money_to_kop(data["hourly_rate"], "hourly_rate")
        if "services" in data: changes["services"] = self._services(data["services"])
        return self.repository.update_room(room_id, changes)

    def available(self, query: dict) -> list[dict]:
        start = parse_datetime(query.get("start", [None])[0], "start")
        end = parse_datetime(query.get("end", [None])[0], "end")
        try:
            capacity_value = int(query.get("capacity", ["0"])[0])
        except (TypeError, ValueError):
            raise ValidationError("Поле 'capacity' має бути додатним цілим числом") from None
        capacity = positive_int(capacity_value, "capacity")
        self.pricing.calculate(start, end, 0)
        return self.repository.available_rooms(
            start.astimezone(timezone.utc).isoformat(), end.astimezone(timezone.utc).isoformat(), capacity)

    def create_booking(self, data: dict) -> dict:
        room_id = positive_int(data.get("room_id"), "room_id")
        start = parse_datetime(data.get("starts_at"), "starts_at")
        if data.get("ends_at") is not None:
            end = parse_datetime(data.get("ends_at"), "ends_at")
        else:
            duration = positive_int(data.get("duration_minutes"), "duration_minutes")
            end = start + timedelta(minutes=duration)
        if start.astimezone(timezone.utc) < datetime.now(timezone.utc):
            raise ValidationError("Не можна створити бронювання в минулому")
        room = self.repository.get_room(room_id)
        room_cost, breakdown = self.pricing.calculate(start, end, int(room["hourly_rate"] * 100))
        service_ids = data.get("service_ids", [])
        if not isinstance(service_ids, list) or any(isinstance(x, bool) or not isinstance(x, int) for x in service_ids):
            raise ValidationError("service_ids має бути списком цілих ID")
        booking = self.repository.create_booking(
            room_id, start.astimezone(timezone.utc).isoformat(), end.astimezone(timezone.utc).isoformat(),
            required_text(data.get("customer_name"), "customer_name"),
            email(data.get("customer_email")), service_ids, room_cost)
        booking["pricing_breakdown"] = breakdown
        booking["currency"] = "UAH"
        return booking
