from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import logging
import re
import time
from datetime import timezone
from urllib.parse import parse_qs, urlparse

from .errors import AppError, NotFoundError, RateLimitError, UnauthorizedError, ValidationError
from .openapi import build_openapi
from .validation import parse_datetime

LOGGER = logging.getLogger("conference-api")


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int = 60):
        self.limit = limit
        self.window = window_seconds
        self.requests = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        bucket = self.requests[key]
        while bucket and bucket[0] <= now - self.window:
            bucket.popleft()
        if len(bucket) >= self.limit:
            raise RateLimitError("Забагато запитів. Спробуйте пізніше")
        bucket.append(now)


def create_handler(service, settings):
    limiter = RateLimiter(settings.rate_limit)

    class ApiHandler(BaseHTTPRequestHandler):
        server_version = "ConferenceAPI/1.0"
        sys_version = ""

        def do_GET(self): self._handle("GET")
        def do_POST(self): self._handle("POST")
        def do_PATCH(self): self._handle("PATCH")
        def do_DELETE(self): self._handle("DELETE")

        def _handle(self, method: str):
            request_id = self.headers.get("X-Request-ID", f"req-{time.time_ns()}")[:100]
            try:
                limiter.check(self.client_address[0])
                parsed = urlparse(self.path)
                path, query = parsed.path.rstrip("/") or "/", parse_qs(parsed.query)
                if path == "/health" and method == "GET":
                    return self._json(200, {"status": "ok", "service": "conference-room-booking-api"}, request_id)
                if path == "/openapi.json" and method == "GET":
                    return self._json(200, build_openapi(), request_id)
                if path == "/docs" and method == "GET":
                    return self._docs(request_id)
                if path == "/api/v1/rooms" and method == "GET":
                    return self._json(200, {"items": service.repository.list_rooms()}, request_id)
                if path == "/api/v1/rooms" and method == "POST":
                    self._authorize()
                    return self._json(201, service.create_room(self._body()), request_id)
                if path == "/api/v1/rooms/available" and method == "GET":
                    return self._json(200, {"items": service.available(query)}, request_id)
                match = re.fullmatch(r"/api/v1/rooms/(\d+)", path)
                if match:
                    room_id = int(match.group(1))
                    if method == "GET": return self._json(200, service.repository.get_room(room_id), request_id)
                    if method == "PATCH":
                        self._authorize(); return self._json(200, service.update_room(room_id, self._body()), request_id)
                    if method == "DELETE":
                        self._authorize(); service.repository.deactivate_room(room_id); return self._empty(204, request_id)
                if path == "/api/v1/bookings" and method == "POST":
                    self._authorize(); return self._json(201, service.create_booking(self._body()), request_id)
                match = re.fullmatch(r"/api/v1/bookings/(\d+)", path)
                if match and method == "GET":
                    return self._json(200, service.repository.get_booking(int(match.group(1))), request_id)
                if path == "/api/v1/reports/business" and method == "GET":
                    self._authorize()
                    start = parse_datetime(query.get("from", [None])[0], "from")
                    end = parse_datetime(query.get("to", [None])[0], "to")
                    if end <= start: raise ValidationError("to має бути пізніше за from")
                    return self._json(200, service.repository.reports(
                        start.astimezone(timezone.utc).isoformat(), end.astimezone(timezone.utc).isoformat()), request_id)
                raise NotFoundError("Маршрут не знайдено")
            except AppError as error:
                self._json(error.status, {"error": {"code": error.code, "message": error.message, "details": error.details}}, request_id)
            except Exception:
                LOGGER.exception("Unhandled request error; request_id=%s", request_id)
                self._json(500, {"error": {"code": "internal_error", "message": "Внутрішня помилка сервера"}}, request_id)

        def _authorize(self):
            supplied = self.headers.get("X-API-Key", "")
            if not hmac.compare_digest(supplied, settings.api_key):
                raise UnauthorizedError("Потрібен дійсний X-API-Key")

        def _body(self) -> dict:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise ValidationError("Некоректний Content-Length") from None
            if length <= 0 or length > 1_000_000:
                raise ValidationError("JSON body відсутній або завеликий")
            try:
                data = json.loads(self.rfile.read(length))
            except (json.JSONDecodeError, UnicodeDecodeError):
                raise ValidationError("Некоректний JSON") from None
            if not isinstance(data, dict):
                raise ValidationError("JSON body має бути об'єктом")
            return data

        def _headers(self, status: int, content_type: str, length: int, request_id: str):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Request-ID", request_id)
            self.end_headers()

        def _json(self, status: int, payload: dict, request_id: str):
            content = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
            self._headers(status, "application/json; charset=utf-8", len(content), request_id)
            self.wfile.write(content)

        def _empty(self, status: int, request_id: str):
            self._headers(status, "application/json; charset=utf-8", 0, request_id)

        def _docs(self, request_id: str):
            content = b'''<!doctype html><html><head><meta charset="utf-8"><title>Conference API Docs</title>
<link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css"></head><body><div id="swagger-ui"></div>
<script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
<script>SwaggerUIBundle({url:'/openapi.json',dom_id:'#swagger-ui',persistAuthorization:true});</script></body></html>'''
            self._headers(200, "text/html; charset=utf-8", len(content), request_id); self.wfile.write(content)

        def log_message(self, fmt, *args):
            LOGGER.info("%s %s", self.address_string(), fmt % args)

    return ApiHandler


def make_server(host, port, service, settings):
    return ThreadingHTTPServer((host, port), create_handler(service, settings))
