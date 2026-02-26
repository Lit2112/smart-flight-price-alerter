"""
Redis cache layer for scraped prices.
Prevents redundant scraping of the same route within the TTL window.
"""
import json
import redis
from datetime import date
from typing import Optional
from app.core.config import settings

_client = redis.from_url(settings.redis_url, decode_responses=True)

# Cache scraped results for 55 minutes (just under the 1h poll interval)
SCRAPE_CACHE_TTL = 55 * 60


def _route_key(origin: str, destination: str, departure_date: Optional[date], return_date: Optional[date] = None) -> str:
    date_part = departure_date.isoformat() if departure_date else "any"
    return_part = return_date.isoformat() if return_date else "oneway"
    return f"scrape:{origin.upper()}:{destination.upper()}:{date_part}:{return_part}"


def cache_scrape_results(
    origin: str,
    destination: str,
    departure_date: Optional[date],
    results: list[dict],
    return_date: Optional[date] = None,
):
    key = _route_key(origin, destination, departure_date, return_date)
    _client.setex(key, SCRAPE_CACHE_TTL, json.dumps(results))


def get_cached_scrape(
    origin: str,
    destination: str,
    departure_date: Optional[date],
    return_date: Optional[date] = None,
) -> Optional[list[dict]]:
    key = _route_key(origin, destination, departure_date, return_date)
    raw = _client.get(key)
    return json.loads(raw) if raw else None
