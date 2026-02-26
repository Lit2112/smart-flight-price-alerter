from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Boolean,
    DateTime, ForeignKey, Date
)
from sqlalchemy.orm import relationship, DeclarativeBase


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    is_active = Column(Boolean, default=True)

    alerts = relationship("Alert", back_populates="user", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")


class Alert(Base):
    """
    A user-defined price alert for a flight route.

    Fields:
    - origin / destination: IATA airport codes (e.g. DUB, BCN)
    - trip_type: "one_way" or "return"
    - departure_date: optional specific date to monitor. If null, monitors the
      cheapest available price across all upcoming dates.
    - return_date: optional return date, only relevant when trip_type is "return".
    - max_duration_hours: optional filter — only consider flights shorter than this.
    - threshold_price: fire the alert when a price at or below this is found.
    - currency: ISO currency code for the threshold.
    - is_active: user can pause/resume an alert.
    - last_triggered_at: prevents duplicate alerts from firing within a short window.
    """
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    origin = Column(String(3), nullable=False)
    destination = Column(String(3), nullable=False)
    departure_date = Column(Date, nullable=True)          # None = any date
    return_date = Column(Date, nullable=True)             # Only used for return trips
    trip_type = Column(String(10), default="one_way")     # "one_way" | "return"
    max_duration_hours = Column(Float, nullable=True)     # None = no limit
    allowed_airlines = Column(String, nullable=True)      # comma-separated e.g. "Ryanair,Aer Lingus"
    threshold_price = Column(Float, nullable=False)
    currency = Column(String(3), default="EUR")

    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_triggered_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="alerts")
    price_snapshots = relationship("PriceSnapshot", back_populates="alert", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="alert", cascade="all, delete-orphan")


class PriceSnapshot(Base):
    """
    A single price observation for a route, captured by the scraper.
    Stores enough info to reconstruct a Google Flights booking URL.
    """
    __tablename__ = "price_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    alert_id = Column(Integer, ForeignKey("alerts.id"), nullable=False)

    origin = Column(String(3), nullable=False)
    destination = Column(String(3), nullable=False)
    departure_date = Column(Date, nullable=True)
    price = Column(Float, nullable=False)
    currency = Column(String(3), default="EUR")
    duration_hours = Column(Float, nullable=True)
    airline = Column(String, nullable=True)
    booking_url = Column(String, nullable=True)   # Direct Google Flights link
    fetched_at = Column(DateTime, default=datetime.utcnow)

    alert = relationship("Alert", back_populates="price_snapshots")


class Notification(Base):
    """
    Record of every alert email sent. Useful for deduplication and audit.
    """
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    alert_id = Column(Integer, ForeignKey("alerts.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    price_snapshot_id = Column(Integer, ForeignKey("price_snapshots.id"), nullable=True)

    price_found = Column(Float, nullable=False)
    sent_at = Column(DateTime, default=datetime.utcnow)
    email_status = Column(String, default="pending")  # pending | sent | failed

    alert = relationship("Alert", back_populates="notifications")
    user = relationship("User", back_populates="notifications")
