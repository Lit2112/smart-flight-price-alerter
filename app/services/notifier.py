"""
Email notification service using SendGrid.
Sends a rich HTML email when a price alert is triggered.
"""
import httpx
from datetime import date
from typing import Optional
from app.core.config import settings
from app.services.scraper import FlightResult


def _build_email_html(
    user_email: str,
    origin: str,
    destination: str,
    price: float,
    threshold: float,
    currency: str,
    departure_date: Optional[date],
    duration_hours: Optional[float],
    airline: Optional[str],
    booking_url: str,
) -> str:
    date_str = departure_date.strftime("%-d %B %Y") if departure_date else "Flexible dates"
    duration_str = f"{duration_hours:.1f}h" if duration_hours else "—"
    airline_str = airline or "Various airlines"
    savings = round(threshold - price, 2)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Flight Price Alert</title>
  <style>
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    body {{ font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; background: #f5f5f0; color: #1a1a1a; }}
    .wrapper {{ max-width: 580px; margin: 40px auto; }}
    .header {{ background: #0a0a0a; color: white; padding: 32px; border-radius: 12px 12px 0 0; }}
    .header .tag {{ font-size: 11px; letter-spacing: 2px; text-transform: uppercase; color: #888; margin-bottom: 12px; }}
    .header h1 {{ font-size: 28px; font-weight: 700; line-height: 1.2; }}
    .header h1 span {{ color: #4ade80; }}
    .body {{ background: white; padding: 32px; }}
    .route {{ display: flex; align-items: center; gap: 12px; margin-bottom: 28px; }}
    .airport {{ font-size: 36px; font-weight: 800; letter-spacing: -1px; }}
    .arrow {{ font-size: 20px; color: #aaa; }}
    .price-block {{ background: #f5f5f0; border-radius: 10px; padding: 24px; margin-bottom: 24px; }}
    .price-label {{ font-size: 11px; letter-spacing: 1.5px; text-transform: uppercase; color: #888; margin-bottom: 6px; }}
    .price {{ font-size: 48px; font-weight: 800; color: #16a34a; letter-spacing: -2px; }}
    .price-sub {{ font-size: 14px; color: #666; margin-top: 4px; }}
    .details {{ display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 16px; margin-bottom: 28px; }}
    .detail-item {{ border-left: 3px solid #e5e5e5; padding-left: 12px; }}
    .detail-label {{ font-size: 11px; text-transform: uppercase; letter-spacing: 1px; color: #999; margin-bottom: 4px; }}
    .detail-value {{ font-size: 15px; font-weight: 600; }}
    .cta {{ display: block; background: #0a0a0a; color: white; text-align: center; padding: 16px; border-radius: 8px; text-decoration: none; font-weight: 700; font-size: 16px; letter-spacing: 0.5px; margin-bottom: 24px; }}
    .footer {{ background: #f5f5f0; padding: 20px 32px; border-radius: 0 0 12px 12px; font-size: 12px; color: #999; text-align: center; }}
  </style>
</head>
<body>
  <div class="wrapper">
    <div class="header">
      <div class="tag">✈ Flight Alert</div>
      <h1>Price drop found.<br><span>{origin} → {destination}</span></h1>
    </div>
    <div class="body">
      <div class="route">
        <span class="airport">{origin}</span>
        <span class="arrow">→</span>
        <span class="airport">{destination}</span>
      </div>

      <div class="price-block">
        <div class="price-label">Price found</div>
        <div class="price">{currency} {price:.0f}</div>
        <div class="price-sub">
          Your threshold was {currency} {threshold:.0f} — you save {currency} {savings:.0f}
        </div>
      </div>

      <div class="details">
        <div class="detail-item">
          <div class="detail-label">Date</div>
          <div class="detail-value">{date_str}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">Duration</div>
          <div class="detail-value">{duration_str}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">Airline</div>
          <div class="detail-value">{airline_str}</div>
        </div>
      </div>

      <a class="cta" href="{booking_url}" target="_blank">
        Book Now on Google Flights →
      </a>

      <p style="font-size: 13px; color: #999; line-height: 1.6;">
        Prices change fast. This deal was found just now and may not last long.
        Click the button above to go directly to Google Flights and complete your booking.
      </p>
    </div>
    <div class="footer">
      You're receiving this because you set up a price alert for {origin} → {destination}.<br>
      Sent to {user_email}
    </div>
  </div>
</body>
</html>"""


async def send_price_alert_email(
    user_email: str,
    origin: str,
    destination: str,
    flight: FlightResult,
    threshold_price: float,
) -> bool:
    """
    Send a price alert email via SendGrid.
    Returns True if sent successfully, False otherwise.
    """
    if not settings.sendgrid_api_key:
        # Dev mode: just log it
        print(
            f"\n[EMAIL - no SendGrid key configured]\n"
            f"To: {user_email}\n"
            f"Subject: ✈️ Price Alert: {origin} → {destination} — {flight.currency} {flight.price:.0f}\n"
            f"Booking URL: {flight.booking_url}\n"
        )
        return True

    html_content = _build_email_html(
        user_email=user_email,
        origin=origin,
        destination=destination,
        price=flight.price,
        threshold=threshold_price,
        currency=flight.currency,
        departure_date=flight.departure_date,
        duration_hours=flight.duration_hours,
        airline=flight.airline,
        booking_url=flight.booking_url,
    )

    subject = f"✈️ {origin} → {destination}: {flight.currency} {flight.price:.0f} — below your threshold!"

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://api.sendgrid.com/v3/mail/send",
                headers={
                    "Authorization": f"Bearer {settings.sendgrid_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "personalizations": [{"to": [{"email": user_email}]}],
                    "from": {
                        "email": settings.sendgrid_from_email,
                        "name": settings.sendgrid_from_name,
                    },
                    "subject": subject,
                    "content": [{"type": "text/html", "value": html_content}],
                },
                timeout=10.0,
            )

        if response.status_code == 202:
            print(f"[Notifier] Email sent to {user_email} for {origin}→{destination} @ {flight.price}")
            return True
        else:
            print(f"[Notifier] SendGrid error {response.status_code}: {response.text}")
            return False

    except Exception as e:
        print(f"[Notifier] Email exception: {e}")
        return False
