# Conference Room Booking API

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[![CI](https://github.com/andrew-berezovskyi/Conference-Booking-API/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-berezovskyi/Conference-Booking-API/actions/workflows/ci.yml)

A Python and SQLite backend for managing conference rooms, finding available rooms, booking time slots, and reporting revenue and utilization. This educational project uses the Python standard library for the application and tests.

## Quick start

Use Python 3.12, the version configured in CI and the Docker image. From the repository root, set a local API key and run the entry point.

```bash
export APP_API_KEY='replace-with-a-long-random-secret'
python main.py
```

In PowerShell, set the key with `$env:APP_API_KEY = 'replace-with-a-long-random-secret'` before running Python. Replace the example value. The Python server reads variables from the environment. Use [the example environment file](.env.example) as a reference.

Open [Swagger UI](http://localhost:8000/docs), download the [OpenAPI 3.1 contract](http://localhost:8000/openapi.json), or check [service health](http://localhost:8000/health). Swagger UI loads assets from a CDN. The service seeds three rooms and projector, Wi-Fi, and sound services on an empty database.

To run the container locally, set `APP_API_KEY` in your shell or a local `.env` file, then run `docker compose up --build`. The Compose stack publishes port 8000 and stores SQLite data in the `conference_data` volume.

| Variable | Purpose | Default |
| --- | --- | --- |
| `APP_HOST` | Listen address | `127.0.0.1` locally |
| `APP_PORT` | HTTP port | `8000` |
| `APP_DB_PATH` | SQLite file | `data/conference_rooms.db` |
| `APP_API_KEY` | Key for protected routes | Development fallback |
| `APP_RATE_LIMIT` | Requests per IP in a 60-second window | `120` |

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Service health |
| GET | `/api/v1/rooms` | List active rooms |
| GET | `/api/v1/rooms/{id}` | Read room details |
| POST | `/api/v1/rooms` | Create a room |
| PATCH | `/api/v1/rooms/{id}` | Update selected room fields |
| DELETE | `/api/v1/rooms/{id}` | Deactivate a room |
| GET | `/api/v1/rooms/available` | Search by time and minimum capacity |
| POST | `/api/v1/bookings` | Book a room and optional services |
| GET | `/api/v1/bookings/{id}` | Read booking details |
| GET | `/api/v1/reports/business` | Revenue, average booking value, room utilization, and popular services |

Write operations and the business report require the `X-API-Key` header. Try these local requests with fictitious data. If needed, replace the example dates with a future window and align the report range with that window.

```bash
curl 'http://localhost:8000/api/v1/rooms/available?start=2030-10-01T10%3A00%3A00%2B03%3A00&end=2030-10-01T14%3A00%3A00%2B03%3A00&capacity=50'

curl -X POST http://localhost:8000/api/v1/bookings \
  -H 'Content-Type: application/json' \
  -H "X-API-Key: $APP_API_KEY" \
  -d '{
    "room_id": 1,
    "customer_name": "Taylor Example",
    "customer_email": "taylor@example.com",
    "starts_at": "2030-10-01T10:00:00+03:00",
    "ends_at": "2030-10-01T14:00:00+03:00",
    "service_ids": [1, 2]
  }'

curl 'http://localhost:8000/api/v1/reports/business?from=2030-10-01T00%3A00%3A00%2B03%3A00&to=2030-11-01T00%3A00%3A00%2B02%3A00' \
  -H "X-API-Key: $APP_API_KEY"
```

Room creation accepts `name`, `capacity`, `hourly_rate`, and an optional `services` array containing `name` and `price` pairs. A booking accepts an end time or `duration_minutes` and returns `room_cost`, `services_cost`, `total_cost`, `currency`, and a segment-by-segment `pricing_breakdown`.

## Pricing and booking rules

| Time band | Hourly-rate multiplier |
| --- | ---: |
| 06:00–09:00 | 0.90 |
| 09:00–12:00 | 1.00 |
| 12:00–14:00 | 1.15 |
| 14:00–18:00 | 1.00 |
| 18:00–23:00 | 0.80 |

Provide ISO 8601 timestamps with time-zone offsets and minute precision. New bookings must start in the future. A booking covers one room on one calendar day from 06:00 through 23:00. The pricing module splits a booking at rate boundaries and calculates fractional hours in minor currency units. For room A at UAH 2,000 per hour, 10:00–14:00 costs UAH 8,600 before services. Each service is charged once. Later catalog price changes preserve the price stored on existing bookings.

SQLite checks for an overlapping confirmed booking and inserts the new booking inside the same `BEGIN IMMEDIATE` transaction. Adjacent slots may share an endpoint. Room deletion deactivates a room and preserves its history, and future confirmed bookings prevent deactivation.

## Code and tests

- [HTTP handler](app/http_api.py) routes requests, validates the API key for protected routes, and maps errors to JSON responses.
- [Service layer](app/service.py) validates inputs and coordinates use cases.
- [Pricing module](app/pricing.py) calculates tariff segments.
- [Repository](app/repository.py) handles parameterized SQL and transactions. [Database setup](app/database.py) defines schema and seed data.
- [OpenAPI module](app/openapi.py) defines the API contract and Swagger UI.

```bash
python -m compileall -q app main.py
python -m unittest discover -v
```

`make check` runs the same checks when Make is available. CI uses Python 3.12. The [pricing tests](tests/test_pricing.py) and [service tests](tests/test_service.py) cover tariff boundaries, validation, seed data, services, and overlapping or adjacent bookings.

## Project status

The repository demonstrates a single-process reference implementation with SQLite, an in-process rate limiter, and shared-key protection for selected endpoints. User accounts, role-based access, payments, and recurring bookings are possible extensions.

## License

The original application code and accompanying documentation are available under the [MIT License](LICENSE). Swagger UI is loaded from a CDN under its own [Apache 2.0 license](https://github.com/swagger-api/swagger-ui/blob/main/LICENSE). Python, SQLite and any container images retain their applicable terms.
