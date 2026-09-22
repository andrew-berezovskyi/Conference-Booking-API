from datetime import datetime, timezone
import sqlite3

from .database import Database
from .errors import ConflictError, NotFoundError, ValidationError


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def room_dict(row, services=None) -> dict:
    return {
        "id": row["id"], "name": row["name"], "capacity": row["capacity"],
        "hourly_rate": row["hourly_rate_kop"] / 100, "is_active": bool(row["is_active"]),
        "services": services or [],
    }


class Repository:
    def __init__(self, database: Database):
        self.db = database

    def list_rooms(self, active_only=True) -> list[dict]:
        with self.db.connect() as con:
            sql = "SELECT * FROM rooms" + (" WHERE is_active = 1" if active_only else "") + " ORDER BY id"
            rows = con.execute(sql).fetchall()
            return [room_dict(row, self._services_for_room(con, row["id"])) for row in rows]

    def get_room(self, room_id: int, connection=None) -> dict:
        own = connection is None
        con = connection or self.db.connect()
        try:
            row = con.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
            if not row:
                raise NotFoundError("Зал не знайдено")
            return room_dict(row, self._services_for_room(con, room_id))
        finally:
            if own:
                con.close()

    @staticmethod
    def _services_for_room(con, room_id: int) -> list[dict]:
        rows = con.execute("""SELECT s.id, s.name, s.price_kop FROM services s
            JOIN room_services rs ON rs.service_id=s.id WHERE rs.room_id=? ORDER BY s.id""", (room_id,)).fetchall()
        return [{"id": r["id"], "name": r["name"], "price": r["price_kop"] / 100} for r in rows]

    def create_room(self, name: str, capacity: int, hourly_rate_kop: int, services: list[dict]) -> dict:
        try:
            with self.db.transaction(immediate=True) as con:
                now = now_iso()
                cur = con.execute("INSERT INTO rooms(name,capacity,hourly_rate_kop,created_at,updated_at) VALUES(?,?,?,?,?)",
                                  (name, capacity, hourly_rate_kop, now, now))
                room_id = cur.lastrowid
                self._replace_services(con, room_id, services)
                return self.get_room(room_id, con)
        except sqlite3.IntegrityError as error:
            raise ConflictError("Зал або послуга з такою назвою вже існує") from error

    def update_room(self, room_id: int, changes: dict) -> dict:
        with self.db.transaction(immediate=True) as con:
            current = self.get_room(room_id, con)
            values = {
                "name": changes.get("name", current["name"]),
                "capacity": changes.get("capacity", current["capacity"]),
                "hourly_rate_kop": changes.get("hourly_rate_kop", int(current["hourly_rate"] * 100)),
            }
            try:
                con.execute("UPDATE rooms SET name=?,capacity=?,hourly_rate_kop=?,updated_at=? WHERE id=?",
                            (values["name"], values["capacity"], values["hourly_rate_kop"], now_iso(), room_id))
                if "services" in changes:
                    self._replace_services(con, room_id, changes["services"])
            except sqlite3.IntegrityError as error:
                raise ConflictError("Зал або послуга з такою назвою вже існує") from error
            return self.get_room(room_id, con)

    @staticmethod
    def _replace_services(con, room_id: int, services: list[dict]) -> None:
        con.execute("DELETE FROM room_services WHERE room_id=?", (room_id,))
        for service in services:
            row = con.execute("SELECT id FROM services WHERE name=? COLLATE NOCASE", (service["name"],)).fetchone()
            if row:
                service_id = row["id"]
                con.execute("UPDATE services SET price_kop=? WHERE id=?", (service["price_kop"], service_id))
            else:
                service_id = con.execute("INSERT INTO services(name,price_kop) VALUES(?,?)",
                                         (service["name"], service["price_kop"])).lastrowid
            con.execute("INSERT INTO room_services(room_id,service_id) VALUES(?,?)", (room_id, service_id))

    def deactivate_room(self, room_id: int) -> None:
        with self.db.transaction(immediate=True) as con:
            self.get_room(room_id, con)
            future = con.execute("SELECT 1 FROM bookings WHERE room_id=? AND status='confirmed' AND ends_at>? LIMIT 1",
                                 (room_id, now_iso())).fetchone()
            if future:
                raise ConflictError("Зал має активні майбутні бронювання")
            con.execute("UPDATE rooms SET is_active=0,updated_at=? WHERE id=?", (now_iso(), room_id))

    def available_rooms(self, starts_at: str, ends_at: str, capacity: int) -> list[dict]:
        with self.db.connect() as con:
            rows = con.execute("""SELECT * FROM rooms r WHERE r.is_active=1 AND r.capacity>=?
                AND NOT EXISTS (SELECT 1 FROM bookings b WHERE b.room_id=r.id AND b.status='confirmed'
                AND b.starts_at < ? AND b.ends_at > ?) ORDER BY r.hourly_rate_kop, r.capacity""",
                (capacity, ends_at, starts_at)).fetchall()
            return [room_dict(row, self._services_for_room(con, row["id"])) for row in rows]

    def create_booking(self, room_id: int, starts_at: str, ends_at: str, customer_name: str,
                       customer_email: str, service_ids: list[int], room_cost_kop: int) -> dict:
        with self.db.transaction(immediate=True) as con:
            room = self.get_room(room_id, con)
            if not room["is_active"]:
                raise ConflictError("Зал неактивний")
            overlap = con.execute("""SELECT 1 FROM bookings WHERE room_id=? AND status='confirmed'
                AND starts_at < ? AND ends_at > ? LIMIT 1""", (room_id, ends_at, starts_at)).fetchone()
            if overlap:
                raise ConflictError("Зал уже заброньований на цей час")
            allowed = {s["id"]: s for s in room["services"]}
            if len(set(service_ids)) != len(service_ids):
                raise ValidationError("service_ids не повинні містити дублікати")
            if any(item not in allowed for item in service_ids):
                raise ValidationError("Обрана послуга недоступна для цього залу")
            services_cost = sum(int(allowed[item]["price"] * 100) for item in service_ids)
            total = room_cost_kop + services_cost
            cur = con.execute("""INSERT INTO bookings(room_id,customer_name,customer_email,starts_at,ends_at,
                room_cost_kop,services_cost_kop,total_cost_kop,created_at) VALUES(?,?,?,?,?,?,?,?,?)""",
                (room_id, customer_name, customer_email, starts_at, ends_at, room_cost_kop, services_cost, total, now_iso()))
            booking_id = cur.lastrowid
            for service_id in service_ids:
                service = allowed[service_id]
                con.execute("INSERT INTO booking_services VALUES(?,?,?,?)",
                            (booking_id, service_id, service["name"], int(service["price"] * 100)))
            return self.get_booking(booking_id, con)

    def get_booking(self, booking_id: int, connection=None) -> dict:
        own = connection is None
        con = connection or self.db.connect()
        try:
            row = con.execute("""SELECT b.*,r.name room_name FROM bookings b JOIN rooms r ON r.id=b.room_id
                WHERE b.id=?""", (booking_id,)).fetchone()
            if not row:
                raise NotFoundError("Бронювання не знайдено")
            services = con.execute("SELECT service_id id,service_name name,price_kop FROM booking_services WHERE booking_id=?",
                                   (booking_id,)).fetchall()
            return {"id": row["id"], "room_id": row["room_id"], "room_name": row["room_name"],
                    "customer_name": row["customer_name"], "customer_email": row["customer_email"],
                    "starts_at": row["starts_at"], "ends_at": row["ends_at"], "status": row["status"],
                    "room_cost": row["room_cost_kop"] / 100, "services_cost": row["services_cost_kop"] / 100,
                    "total_cost": row["total_cost_kop"] / 100,
                    "services": [{"id": s["id"], "name": s["name"], "price": s["price_kop"] / 100} for s in services]}
        finally:
            if own:
                con.close()

    def reports(self, starts_at: str, ends_at: str) -> dict:
        with self.db.connect() as con:
            summary = con.execute("""SELECT COUNT(*) booking_count,COALESCE(SUM(total_cost_kop),0) revenue,
                COALESCE(AVG(total_cost_kop),0) average_check FROM bookings
                WHERE status='confirmed' AND starts_at>=? AND starts_at<?""", (starts_at, ends_at)).fetchone()
            rooms = con.execute("""SELECT r.id,r.name,COUNT(b.id) bookings,COALESCE(SUM(b.total_cost_kop),0) revenue,
                COALESCE(SUM((julianday(b.ends_at)-julianday(b.starts_at))*24),0) booked_hours
                FROM rooms r LEFT JOIN bookings b ON b.room_id=r.id AND b.status='confirmed'
                AND b.starts_at>=? AND b.starts_at<? GROUP BY r.id ORDER BY revenue DESC""", (starts_at, ends_at)).fetchall()
            services = con.execute("""SELECT bs.service_name name,COUNT(*) selections,SUM(bs.price_kop) revenue
                FROM booking_services bs JOIN bookings b ON b.id=bs.booking_id
                WHERE b.status='confirmed' AND b.starts_at>=? AND b.starts_at<?
                GROUP BY bs.service_name ORDER BY selections DESC""", (starts_at, ends_at)).fetchall()
            return {
                "period": {"from": starts_at, "to": ends_at},
                "summary": {"booking_count": summary["booking_count"], "revenue": summary["revenue"] / 100,
                            "average_check": round(summary["average_check"] / 100, 2)},
                "rooms": [{"room_id": r["id"], "room_name": r["name"], "bookings": r["bookings"],
                           "revenue": r["revenue"] / 100, "booked_hours": round(r["booked_hours"], 2)} for r in rooms],
                "services": [{"name": s["name"], "selections": s["selections"], "revenue": s["revenue"] / 100} for s in services],
            }
