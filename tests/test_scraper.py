"""
Unit tests for scraper helper functions.
No browser or network needed.
"""
from app.services.scraper import _parse_price, _parse_duration, build_direct_booking_url
from datetime import date


class TestParsePice:
    def test_euro_symbol(self):
        assert _parse_price("€49") == 49.0

    def test_dollar_symbol(self):
        assert _parse_price("$123") == 123.0

    def test_with_decimals(self):
        assert _parse_price("€49.99") == 49.99

    def test_with_comma_thousands(self):
        assert _parse_price("1,234") == 1234.0

    def test_garbage_returns_none(self):
        assert _parse_price("N/A") is None

    def test_empty_returns_none(self):
        assert _parse_price("") is None


class TestParseDuration:
    def test_hours_and_minutes(self):
        assert _parse_duration("2 hr 30 min") == 2.5

    def test_hours_only(self):
        assert _parse_duration("3 hr") == 3.0

    def test_short_format(self):
        assert _parse_duration("1h 45m") == 1.75

    def test_minutes_only(self):
        assert _parse_duration("90 min") == 1.5

    def test_unrecognised_returns_none(self):
        assert _parse_duration("direct") is None


class TestBookingUrl:
    def test_url_contains_origin_and_destination(self):
        url = build_direct_booking_url("DUB", "BCN")
        assert "DUB" in url
        assert "BCN" in url

    def test_url_with_date(self):
        url = build_direct_booking_url("DUB", "BCN", date(2025, 8, 15))
        assert "2025-08-15" in url

    def test_return_trip_url_includes_return_date(self):
        url = build_direct_booking_url("DUB", "BCN", date(2025, 8, 15), date(2025, 8, 22))
        assert "2025-08-15" in url
        assert "2025-08-22" in url

    def test_one_way_url_no_return_date(self):
        url = build_direct_booking_url("DUB", "BCN", date(2025, 8, 15))
        assert "return_date" not in url
