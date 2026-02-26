"""
Google Flights scraper using Playwright.

Scrapes the cheapest available flights for a given route and optional date.
Returns a list of FlightResult objects, each containing price, duration,
airline, and a direct booking URL.

Anti-detection notes:
- Uses a realistic viewport and user agent
- Adds randomised delays between actions
- Runs headless but with args that reduce bot fingerprinting
- Respects Google's rate limits — do not call more than once per route per hour

Limitations:
- Google Flights HTML structure changes periodically. If scraping breaks,
  check the CSS selectors in _parse_results() first.
  Current selectors (as of Feb 2026):
    - Flight card:  .Ir0Voe
    - Price:        .YMlIz
- Playwright must be installed with: playwright install chromium
"""
import asyncio
import random
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from playwright.async_api import async_playwright, Page, TimeoutError as PlaywrightTimeout


@dataclass
class FlightResult:
    origin: str
    destination: str
    price: float
    currency: str
    departure_date: Optional[date]
    duration_hours: Optional[float]
    airline: Optional[str]
    booking_url: str


def build_direct_booking_url(
    origin: str,
    destination: str,
    departure_date: Optional[date] = None,
    return_date: Optional[date] = None,
) -> str:
    """
    Build a Google Flights URL for one-way or return search.
    Included in alert emails as the 'Book Now' link.
    """
    base = (
        f"https://www.google.com/travel/flights?"
        f"q=flights+from+{origin}+to+{destination}"
        f"&hl=en"
    )
    if departure_date:
        base += f"&tfs=departure_date:{departure_date.strftime('%Y-%m-%d')}"
    if return_date:
        base += f",return_date:{return_date.strftime('%Y-%m-%d')}"
    return base


async def _random_delay(min_ms: int = 800, max_ms: int = 2200):
    """Add a human-like random delay between actions."""
    await asyncio.sleep(random.uniform(min_ms / 1000, max_ms / 1000))


async def _parse_results(
    page: Page,
    origin: str,
    destination: str,
    departure_date: Optional[date],
    return_date: Optional[date],
    max_duration_hours: Optional[float],
    currency: str,
) -> list[FlightResult]:
    """
    Parse flight results from the current Google Flights page.

    Selectors last verified: Feb 2026
    - .Ir0Voe  — flight card wrapper
    - .YMlIz   — price element within each card
    """
    results = []

    try:
        await page.wait_for_selector('.Ir0Voe', timeout=15000)
        await _random_delay(500, 1000)

        flight_cards = await page.query_selector_all('.Ir0Voe')

        for card in flight_cards[:10]:  # Cap at 10 results per scrape
            try:
                # --- Price ---
                price_el = await card.query_selector('.YMlIz')
                if not price_el:
                    continue

                price_text = await price_el.inner_text()
                price = _parse_price(price_text)
                if price is None:
                    continue

                # --- Duration ---
                duration_hours = None
                duration_els = await card.query_selector_all('span')
                for el in duration_els:
                    text = await el.inner_text()
                    if "hr" in text or "h " in text or "min" in text:
                        duration_hours = _parse_duration(text)
                        break

                # Apply max duration filter
                if max_duration_hours and duration_hours and duration_hours > max_duration_hours:
                    continue

                # --- Airline ---
                airline = None
                airline_el = await card.query_selector('img[alt]')
                if airline_el:
                    airline = await airline_el.get_attribute("alt")

                booking_url = build_direct_booking_url(origin, destination, departure_date, return_date)

                results.append(FlightResult(
                    origin=origin,
                    destination=destination,
                    price=price,
                    currency=currency,
                    departure_date=departure_date,
                    duration_hours=duration_hours,
                    airline=airline,
                    booking_url=booking_url,
                ))

            except Exception:
                continue

    except PlaywrightTimeout:
        print(f"[Scraper] Timed out waiting for results on {origin}→{destination}")

    return results


def _parse_price(text: str) -> Optional[float]:
    """Extract a numeric price from text like '€49', '$123', '1,234'."""
    import re
    cleaned = re.sub(r"[^\d.,]", "", text).replace(",", "")
    try:
        return float(cleaned)
    except ValueError:
        return None


def _parse_duration(text: str) -> Optional[float]:
    """
    Parse duration strings like '2 hr 30 min', '1h 45m', '3 hr' into decimal hours.
    """
    import re
    hours = 0.0
    minutes = 0.0
    h_match = re.search(r"(\d+)\s*h(?:r)?", text)
    m_match = re.search(r"(\d+)\s*m(?:in)?", text)
    if h_match:
        hours = float(h_match.group(1))
    if m_match:
        minutes = float(m_match.group(1))
    if hours == 0 and minutes == 0:
        return None
    return round(hours + minutes / 60, 2)


async def scrape_google_flights(
    origin: str,
    destination: str,
    departure_date: Optional[date] = None,
    return_date: Optional[date] = None,
    trip_type: str = "one_way",
    max_duration_hours: Optional[float] = None,
    currency: str = "EUR",
) -> list[FlightResult]:
    """
    Main entry point. Launches a headless Chromium browser, navigates to
    Google Flights, and returns parsed flight results.

    Args:
        origin: IATA origin airport code (e.g. "DUB")
        destination: IATA destination airport code (e.g. "BCN")
        departure_date: optional specific date. If None, scrapes the
                        cheapest upcoming flights (Google's default view).
        return_date: optional return date, only used when trip_type is "return".
        trip_type: "one_way" or "return".
        max_duration_hours: if set, filters out flights longer than this.
        currency: used to label results (Google shows local currency).

    Returns:
        List of FlightResult objects, sorted cheapest first.
    """
    trip_param = "round-trip" if trip_type == "return" else "one-way"

    if departure_date:
        date_str = departure_date.strftime("%Y-%m-%d")
        url = (
            f"https://www.google.com/travel/flights?"
            f"q={trip_param}+flights+from+{origin}+to+{destination}+on+{date_str}"
            f"&hl=en"
        )
        if trip_type == "return" and return_date:
            url += f"+returning+{return_date.strftime('%Y-%m-%d')}"
    else:
        url = (
            f"https://www.google.com/travel/flights?"
            f"q={trip_param}+flights+from+{origin}+to+{destination}"
            f"&hl=en"
        )

    print(f"[Scraper] Fetching: {origin} → {destination} | date={departure_date} | url={url}")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
            ],
        )

        context = await browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            locale="en-GB",
        )

        await context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )

        page = await context.new_page()

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await _random_delay(1500, 3000)

            # Dismiss cookie consent if it appears
            try:
                consent_btn = await page.query_selector('button[aria-label*="Accept"]')
                if consent_btn:
                    await consent_btn.click()
                    await _random_delay()
            except Exception:
                pass

            results = await _parse_results(
                page, origin, destination, departure_date, return_date, max_duration_hours, currency
            )

        except Exception as e:
            print(f"[Scraper] Error scraping {origin}→{destination}: {e}")
            results = []

        finally:
            await browser.close()

    results.sort(key=lambda r: r.price)
    print(f"[Scraper] Found {len(results)} results for {origin}→{destination}")
    return results
