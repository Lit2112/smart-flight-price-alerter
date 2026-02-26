"""
Celery tasks for the Flight Price Tracker.

Task flow:
  Celery Beat (scheduler)
      └─▶ poll_all_alerts()          [runs every POLL_INTERVAL_SECONDS]
              └─▶ check_alert(id)    [one task per active alert, runs in parallel]
                      └─▶ scrape Google Flights
                      └─▶ compare against threshold
                      └─▶ send email + store notification if triggered

Deduplication:
  - Redis cache prevents re-scraping the same route within 55 minutes.
  - last_triggered_at prevents re-alerting for the same route within 23 hours,
    even if the price stays low (avoids inbox flooding).
"""
import asyncio
from datetime import datetime, timedelta, date as date_type
from typing import Optional

from celery import Celery
from app.core.config import settings

celery_app = Celery(
    "flight_tracker",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "poll-all-alerts": {
            "task": "app.workers.celery_worker.poll_all_alerts",
            "schedule": settings.poll_interval_seconds,
        }
    },
)

# Don't re-alert for the same route within this window
ALERT_COOLDOWN_HOURS = 23


@celery_app.task(name="app.workers.celery_worker.poll_all_alerts")
def poll_all_alerts():
    """Enqueue a check task for every active alert."""
    from app.db.session import SessionLocal
    from app.db.models import Alert

    db = SessionLocal()
    try:
        alerts = db.query(Alert).filter(Alert.is_active == True).all()
        print(f"[poll_all_alerts] Dispatching checks for {len(alerts)} active alerts")
        for alert in alerts:
            check_alert.delay(alert.id)
    finally:
        db.close()


@celery_app.task(
    name="app.workers.celery_worker.check_alert",
    bind=True,
    max_retries=3,
    default_retry_delay=120,
)
def check_alert(self, alert_id: int):
    """
    Core task: scrape flights for one alert and fire an email if the price
    is at or below the user's threshold.
    """
    from app.db.session import SessionLocal
    from app.db.models import Alert, PriceSnapshot, Notification, User
    from app.services.scraper import scrape_google_flights, FlightResult
    from app.services.notifier import send_price_alert_email
    from app.services.cache import get_cached_scrape, cache_scrape_results

    db = SessionLocal()
    try:
        alert = db.query(Alert).filter(Alert.id == alert_id).first()
        if not alert or not alert.is_active:
            return

        user = db.query(User).filter(User.id == alert.user_id, User.is_active == True).first()
        if not user:
            return

        # --- Cooldown check ---
        if alert.last_triggered_at:
            cooldown_until = alert.last_triggered_at + timedelta(hours=ALERT_COOLDOWN_HOURS)
            if datetime.utcnow() < cooldown_until:
                print(f"[check_alert] Alert {alert_id} in cooldown until {cooldown_until}")
                return

        # --- Cache check ---
        departure_date = alert.departure_date  # may be None
        cached = get_cached_scrape(alert.origin, alert.destination, departure_date, alert.return_date)

        if cached:
            print(f"[check_alert] Cache hit for {alert.origin}→{alert.destination}")
            flight_dicts = cached
        else:
            # Scrape Google Flights
            results: list[FlightResult] = asyncio.run(
                scrape_google_flights(
                    origin=alert.origin,
                    destination=alert.destination,
                    departure_date=departure_date,
                    return_date=alert.return_date,
                    trip_type=alert.trip_type,
                    max_duration_hours=alert.max_duration_hours,
                    currency=alert.currency,
                )
            )

            flight_dicts = [
                {
                    "price": r.price,
                    "currency": r.currency,
                    "duration_hours": r.duration_hours,
                    "airline": r.airline,
                    "booking_url": r.booking_url,
                    "departure_date": r.departure_date.isoformat() if r.departure_date else None,
                }
                for r in results
            ]
            cache_scrape_results(alert.origin, alert.destination, departure_date, flight_dicts, alert.return_date)

            # Persist snapshots
            for r in results:
                snapshot = PriceSnapshot(
                    alert_id=alert.id,
                    origin=alert.origin,
                    destination=alert.destination,
                    departure_date=r.departure_date,
                    price=r.price,
                    currency=r.currency,
                    duration_hours=r.duration_hours,
                    airline=r.airline,
                    booking_url=r.booking_url,
                )
                db.add(snapshot)
            db.commit()

        if not flight_dicts:
            print(f"[check_alert] No results for alert {alert_id}")
            return

        # --- Filter by allowed airlines ---
        if alert.allowed_airlines:
            allowed = [a.strip().lower() for a in alert.allowed_airlines.split(",")]
            filtered = [
                f for f in flight_dicts
                if f.get("airline") and f["airline"].lower() in allowed
            ]
            if filtered:
                flight_dicts = filtered
            else:
                print(f"[check_alert] No results matching allowed airlines: {alert.allowed_airlines}")
                return

        # --- Find cheapest qualifying flight ---
        cheapest = min(flight_dicts, key=lambda f: f["price"])

        print(
            f"[check_alert] Alert {alert_id} | cheapest={cheapest['price']} "
            f"threshold={alert.threshold_price}"
        )

        if cheapest["price"] <= alert.threshold_price:
            # Reconstruct a FlightResult-like object for the notifier
            from app.services.scraper import FlightResult
            flight = FlightResult(
                origin=alert.origin,
                destination=alert.destination,
                price=cheapest["price"],
                currency=cheapest.get("currency", alert.currency),
                departure_date=(
                    date_type.fromisoformat(cheapest["departure_date"])
                    if cheapest.get("departure_date") else departure_date
                ),
                duration_hours=cheapest.get("duration_hours"),
                airline=cheapest.get("airline"),
                booking_url=cheapest["booking_url"],
            )

            email_sent = asyncio.run(
                send_price_alert_email(
                    user_email=user.email,
                    origin=alert.origin,
                    destination=alert.destination,
                    flight=flight,
                    threshold_price=alert.threshold_price,
                )
            )

            # Record notification
            notification = Notification(
                alert_id=alert.id,
                user_id=user.id,
                price_found=flight.price,
                email_status="sent" if email_sent else "failed",
            )
            db.add(notification)

            alert.last_triggered_at = datetime.utcnow()
            db.commit()

    except Exception as exc:
        db.rollback()
        print(f"[check_alert] Error on alert {alert_id}: {exc}")
        raise self.retry(exc=exc)
    finally:
        db.close()
