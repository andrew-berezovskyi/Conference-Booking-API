from contextlib import contextmanager
from pathlib import Path
import sqlite3
from uuid import uuid4


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS rooms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    capacity INTEGER NOT NULL CHECK(capacity > 0),
    hourly_rate_kop INTEGER NOT NULL CHECK(hourly_rate_kop >= 0),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS services (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    price_kop INTEGER NOT NULL CHECK(price_kop >= 0)
);
CREATE TABLE IF NOT EXISTS room_services (
    room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
    service_id INTEGER NOT NULL REFERENCES services(id),
    PRIMARY KEY(room_id, service_id)
);
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id INTEGER NOT NULL REFERENCES rooms(id),
    customer_name TEXT NOT NULL,
    customer_email TEXT NOT NULL,
    starts_at TEXT NOT NULL,
    ends_at TEXT NOT NULL,
    room_cost_kop INTEGER NOT NULL,
    services_cost_kop INTEGER NOT NULL,
    total_cost_kop INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'confirmed' CHECK(status IN ('confirmed','cancelled')),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS booking_services (
    booking_id INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    service_id INTEGER NOT NULL REFERENCES services(id),
    service_name TEXT NOT NULL,
    price_kop INTEGER NOT NULL,
    PRIMARY KEY(booking_id, service_id)
);
CREATE INDEX IF NOT EXISTS idx_bookings_room_time
ON bookings(room_id, starts_at, ends_at) WHERE status = 'confirmed';
"""


class Database:
    def __init__(self, path: str):
        self.path = path
        self._memory_uri = f"file:conference_api_{uuid4().hex}?mode=memory&cache=shared"
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._memory_connection = None

    def connect(self) -> sqlite3.Connection:
        if self.path == ":memory:":
            if self._memory_connection is None:
                self._memory_connection = sqlite3.connect(
                    self._memory_uri, uri=True,
                    check_same_thread=False, isolation_level=None
                )
                self._configure(self._memory_connection)
            connection = sqlite3.connect(
                self._memory_uri, uri=True,
                check_same_thread=False, isolation_level=None
            )
        else:
            connection = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        self._configure(connection)
        return connection

    @staticmethod
    def _configure(connection: sqlite3.Connection) -> None:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        if connection.execute("PRAGMA database_list").fetchone()[2]:
            connection.execute("PRAGMA journal_mode = WAL")

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(SCHEMA)
            self._seed(connection)

    @staticmethod
    def _seed(connection: sqlite3.Connection) -> None:
        now = "2026-01-01T00:00:00+00:00"
        services = [("Проєктор", 50_000), ("Wi-Fi", 30_000), ("Звук", 70_000)]
        connection.executemany(
            "INSERT OR IGNORE INTO services(name, price_kop) VALUES (?, ?)", services
        )
        rooms = [("Зал А", 50, 200_000), ("Зал B", 100, 350_000), ("Зал C", 30, 150_000)]
        connection.executemany(
            "INSERT OR IGNORE INTO rooms(name, capacity, hourly_rate_kop, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            [(name, capacity, rate, now, now) for name, capacity, rate in rooms],
        )
        connection.execute("INSERT OR IGNORE INTO room_services(room_id, service_id) SELECT r.id, s.id FROM rooms r CROSS JOIN services s")

    @contextmanager
    def transaction(self, immediate: bool = False):
        connection = self.connect()
        try:
            connection.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
