from datetime import datetime, date
from typing import Optional, List
from pydantic import BaseModel, EmailStr, field_validator


# --- User ---

class UserCreate(BaseModel):
    email: EmailStr


class UserResponse(BaseModel):
    id: int
    email: str
    created_at: datetime
    is_active: bool

    model_config = {"from_attributes": True}


# --- Helpers ---

def airlines_to_str(value: Optional[List[str]]) -> Optional[str]:
    """Convert list to comma-separated string for DB storage."""
    if not value:
        return None
    return ",".join(v.strip() for v in value if v.strip())


def airlines_to_list(value: Optional[str]) -> Optional[List[str]]:
    """Convert comma-separated DB string to list for API responses."""
    if not value:
        return None
    return [a.strip() for a in value.split(",") if a.strip()]


# --- Alert ---

class AlertCreate(BaseModel):
    origin: str
    destination: str
    threshold_price: float
    currency: str = "EUR"
    trip_type: str = "one_way"                   # "one_way" | "return"
    departure_date: Optional[date] = None
    return_date: Optional[date] = None           # Required when trip_type is "return"
    max_duration_hours: Optional[float] = None
    allowed_airlines: Optional[List[str]] = None # e.g. ["Ryanair", "Aer Lingus"]

    @field_validator("origin", "destination")
    @classmethod
    def uppercase_iata(cls, v: str) -> str:
        if len(v) != 3:
            raise ValueError("IATA codes must be exactly 3 characters")
        return v.upper()

    @field_validator("threshold_price")
    @classmethod
    def positive_price(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("Threshold price must be positive")
        return v

    @field_validator("trip_type")
    @classmethod
    def valid_trip_type(cls, v: str) -> str:
        if v not in ("one_way", "return"):
            raise ValueError("trip_type must be 'one_way' or 'return'")
        return v

    def model_post_init(self, __context) -> None:
        if self.return_date and self.departure_date and self.return_date <= self.departure_date:
            raise ValueError("return_date must be after departure_date")

    model_config = {
        "json_schema_extra": {
            "example": {
                "origin": "DUB",
                "destination": "BCN",
                "threshold_price": 149.99,
                "currency": "EUR",
                "trip_type": "return",
                "departure_date": "2025-08-15",
                "return_date": "2025-08-22",
                "max_duration_hours": 4.0,
                "allowed_airlines": ["Ryanair", "Aer Lingus"],
            }
        }
    }


class AlertUpdate(BaseModel):
    threshold_price: Optional[float] = None
    max_duration_hours: Optional[float] = None
    return_date: Optional[date] = None
    allowed_airlines: Optional[List[str]] = None
    is_active: Optional[bool] = None


class AlertResponse(BaseModel):
    id: int
    user_id: int
    origin: str
    destination: str
    trip_type: str
    departure_date: Optional[date]
    return_date: Optional[date]
    max_duration_hours: Optional[float]
    allowed_airlines: Optional[List[str]]
    threshold_price: float
    currency: str
    is_active: bool
    created_at: datetime
    last_triggered_at: Optional[datetime]

    @field_validator("allowed_airlines", mode="before")
    @classmethod
    def parse_airlines(cls, v):
        if isinstance(v, str):
            return airlines_to_list(v)
        return v

    model_config = {"from_attributes": True}


# --- Price Snapshots ---

class PriceSnapshotResponse(BaseModel):
    id: int
    origin: str
    destination: str
    departure_date: Optional[date]
    price: float
    currency: str
    duration_hours: Optional[float]
    airline: Optional[str]
    booking_url: Optional[str]
    fetched_at: datetime

    model_config = {"from_attributes": True}


# --- Notifications ---

class NotificationResponse(BaseModel):
    id: int
    alert_id: int
    price_found: float
    sent_at: datetime
    email_status: str

    model_config = {"from_attributes": True}
