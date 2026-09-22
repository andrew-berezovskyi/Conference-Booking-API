def build_openapi() -> dict:
    error = {"type": "object", "properties": {"error": {"type": "object", "properties": {
        "code": {"type": "string"}, "message": {"type": "string"}, "details": {"type": "object"}}}}}
    service = {"type": "object", "required": ["name", "price"], "properties": {
        "name": {"type": "string", "example": "Проєктор"}, "price": {"type": "number", "example": 500}}}
    room_input = {"type": "object", "required": ["name", "capacity", "hourly_rate"], "properties": {
        "name": {"type": "string", "example": "Зал D"}, "capacity": {"type": "integer", "minimum": 1, "example": 70},
        "hourly_rate": {"type": "number", "minimum": 0, "example": 2500},
        "services": {"type": "array", "items": service}}}
    response = lambda description="Успішна відповідь": {"description": description, "content": {"application/json": {"schema": {"type": "object"}}}}
    errors = {"400": {"description": "Помилка валідації", "content": {"application/json": {"schema": error}}},
              "401": {"description": "Невірний API key"}, "404": {"description": "Не знайдено"},
              "409": {"description": "Конфлікт даних"}, "429": {"description": "Перевищено ліміт запитів"}}
    secured = [{"ApiKeyAuth": []}]
    return {
        "openapi": "3.1.0", "info": {"title": "Conference Room Booking API", "version": "1.0.0",
        "description": "API керування конференц-залами, бронюваннями, тарифами та бізнес-аналітикою."},
        "servers": [{"url": "http://localhost:8000"}],
        "tags": [{"name": "Rooms"}, {"name": "Bookings"}, {"name": "Reports"}, {"name": "System"}],
        "components": {"securitySchemes": {"ApiKeyAuth": {"type": "apiKey", "in": "header", "name": "X-API-Key"}}},
        "paths": {
            "/health": {"get": {"tags": ["System"], "summary": "Перевірити стан API", "responses": {"200": response()}}},
            "/api/v1/rooms": {
                "get": {"tags": ["Rooms"], "summary": "Отримати список залів", "responses": {"200": response()}},
                "post": {"tags": ["Rooms"], "summary": "Додати зал", "security": secured,
                    "requestBody": {"required": True, "content": {"application/json": {"schema": room_input}}},
                    "responses": {"201": response("Зал створено"), **errors}}},
            "/api/v1/rooms/available": {"get": {"tags": ["Rooms"], "summary": "Знайти вільні зали",
                "parameters": [{"name": "start", "in": "query", "required": True, "schema": {"type": "string", "format": "date-time"}},
                    {"name": "end", "in": "query", "required": True, "schema": {"type": "string", "format": "date-time"}},
                    {"name": "capacity", "in": "query", "required": True, "schema": {"type": "integer", "minimum": 1}}],
                "responses": {"200": response(), **errors}}},
            "/api/v1/rooms/{room_id}": {
                "parameters": [{"name": "room_id", "in": "path", "required": True, "schema": {"type": "integer"}}],
                "get": {"tags": ["Rooms"], "summary": "Отримати зал", "responses": {"200": response(), **errors}},
                "patch": {"tags": ["Rooms"], "summary": "Оновити зал", "security": secured,
                    "requestBody": {"required": True, "content": {"application/json": {"schema": room_input}}},
                    "responses": {"200": response(), **errors}},
                "delete": {"tags": ["Rooms"], "summary": "Видалити (деактивувати) зал", "security": secured,
                    "responses": {"204": {"description": "Зал деактивовано"}, **errors}}},
            "/api/v1/bookings": {"post": {"tags": ["Bookings"], "summary": "Забронювати зал", "security": secured,
                "requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object",
                    "required": ["room_id", "customer_name", "customer_email", "starts_at"], "properties": {
                    "room_id": {"type": "integer", "example": 1}, "customer_name": {"type": "string", "example": "Іван Петренко"},
                    "customer_email": {"type": "string", "format": "email", "example": "ivan@example.com"},
                    "starts_at": {"type": "string", "format": "date-time", "example": "2026-10-01T10:00:00+03:00"},
                    "ends_at": {"type": "string", "format": "date-time", "example": "2026-10-01T14:00:00+03:00"},
                    "duration_minutes": {"type": "integer", "minimum": 1, "description": "Альтернатива ends_at"},
                    "service_ids": {"type": "array", "items": {"type": "integer"}, "example": [1, 2]}}}}}},
                "responses": {"201": response("Бронювання створено"), **errors}}},
            "/api/v1/bookings/{booking_id}": {"get": {"tags": ["Bookings"], "summary": "Отримати бронювання",
                "parameters": [{"name": "booking_id", "in": "path", "required": True, "schema": {"type": "integer"}}],
                "responses": {"200": response(), **errors}}},
            "/api/v1/reports/business": {"get": {"tags": ["Reports"], "summary": "Звіт про дохід, зали й послуги", "security": secured,
                "parameters": [{"name": "from", "in": "query", "required": True, "schema": {"type": "string", "format": "date-time"}},
                    {"name": "to", "in": "query", "required": True, "schema": {"type": "string", "format": "date-time"}}],
                "responses": {"200": response(), **errors}}}
        }
    }
