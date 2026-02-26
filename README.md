# ✈️ Flight Price Tracker

A production-grade backend service that monitors flight prices by scraping Google Flights and sends email alerts when a price drops below your defined threshold.

**Stack:** FastAPI · PostgreSQL · Redis · Celery · Playwright · SendGrid · Docker

---

## How it works

1. A user registers and creates a **price alert** — specifying origin, destination, threshold price, and optionally a travel date and max flight duration.
2. **Celery Beat** triggers a polling task on a schedule (default: every hour).
3. Each active alert gets its own **Celery task**, which scrapes Google Flights via **Playwright** for the specified route.
4. Scraped prices are cached in **Redis** for 55 minutes — so multiple alerts for the same route don't result in repeated scraping.
5. If the cheapest found price is **≤ threshold**, an **HTML email** is sent via SendGrid with the price, flight details, and a direct link to book on Google Flights.
6. A **23-hour cooldown** prevents repeat notifications for the same sustained low price.

```
Celery Beat (hourly)
    └─▶ poll_all_alerts
            └─▶ check_alert (per alert, parallel)
                    ├─▶ Redis cache hit? Use it.
                    └─▶ Cache miss → Playwright scrapes Google Flights
                                → Store PriceSnapshot in Postgres
                                → Price ≤ threshold?
                                    └─▶ Send email via SendGrid
                                    └─▶ Store Notification record
```

---

## Getting Started

### Prerequisites
- Docker & Docker Compose
- A free [SendGrid](https://sendgrid.com) account for email alerts

### Setup

```bash
git clone https://github.com/yourusername/flight-price-tracker
cd flight-price-tracker

cp .env.example .env
# Edit .env — at minimum set SENDGRID_API_KEY and SENDGRID_FROM_EMAIL

docker compose up --build
```

| Service | URL |
|---------|-----|
| API + Swagger docs | http://localhost:8000/docs |
| Flower (Celery monitor) | http://localhost:5555 |

### Running Tests

Tests use SQLite in-memory — no Postgres or Redis needed:

```bash
pip install -r requirements.txt
pytest tests/ -v
```

---

## API Reference

### Users

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/users/` | Register a user |
| `GET` | `/api/v1/users/{id}` | Get user |
| `DELETE` | `/api/v1/users/{id}` | Delete user |

### Alerts

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/users/{id}/alerts/` | Create alert |
| `GET` | `/api/v1/users/{id}/alerts/` | List alerts |
| `PATCH` | `/api/v1/users/{id}/alerts/{alert_id}` | Update threshold / pause |
| `DELETE` | `/api/v1/users/{id}/alerts/{alert_id}` | Delete alert |
| `GET` | `/api/v1/users/{id}/alerts/{alert_id}/prices` | Price history |
| `GET` | `/api/v1/users/{id}/alerts/{alert_id}/notifications` | Email history |
| `POST` | `/api/v1/users/{id}/alerts/{alert_id}/check` | Trigger immediate check |

### Example: Create an alert

```json
POST /api/v1/users/1/alerts/
{
  "origin": "DUB",
  "destination": "BCN",
  "threshold_price": 49.99,
  "currency": "EUR",
  "departure_date": "2025-08-15",
  "max_duration_hours": 4.0
}
```

`departure_date` and `max_duration_hours` are optional. If omitted, the scraper looks for the cheapest available flight on any date.

---

## Alert Email

When a price is found below the threshold, the user receives an email with:
- The found price vs. their threshold and savings
- Departure date, duration, and airline
- A **"Book Now"** button linking directly to Google Flights

---

## Project Structure

```
flight-price-tracker/
├── app/
│   ├── api/
│   │   ├── alerts.py          # Alert endpoints
│   │   ├── users.py           # User endpoints
│   │   └── schemas.py         # Pydantic models
│   ├── core/
│   │   └── config.py          # Settings from .env
│   ├── db/
│   │   ├── models.py          # SQLAlchemy ORM models
│   │   └── session.py         # DB session
│   ├── services/
│   │   ├── scraper.py         # Playwright Google Flights scraper
│   │   ├── notifier.py        # SendGrid email with HTML template
│   │   └── cache.py           # Redis price caching
│   ├── workers/
│   │   └── celery_worker.py   # Celery tasks + beat schedule
│   └── main.py
├── tests/
│   ├── test_api.py            # API tests (SQLite)
│   └── test_scraper.py        # Scraper unit tests
├── .github/workflows/ci.yml
├── docker-compose.yml
├── Dockerfile                 # Includes Playwright + Chromium install
├── requirements.txt
└── .env.example
```

---

## Scraper Notes

The Google Flights scraper (`app/services/scraper.py`) uses Playwright with several anti-detection measures:
- Randomised delays between actions
- Realistic viewport and user agent
- WebDriver fingerprint masking

Google periodically changes their HTML structure. If scraping breaks, the CSS selectors in `_parse_results()` are the first place to check.

---

## Ideas for Extension

- **Auth layer** — JWT so users can only manage their own alerts
- **Percentile-based alerting** — alert when price is cheaper than X% of historical prices for that route (requires accumulating historical data over time)
- **Frontend dashboard** — React UI with price history charts
- **Multiple notification channels** — Telegram, push notifications
- **Rate limiting** — protect the API with per-user limits
- **Flexible poll schedules** — let users choose how often their alert is checked
