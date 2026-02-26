from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.db.models import Alert, User, PriceSnapshot, Notification
from app.api.schemas import airlines_to_str, (
    AlertCreate, AlertUpdate, AlertResponse,
    PriceSnapshotResponse, NotificationResponse,
)

router = APIRouter(prefix="/users/{user_id}/alerts", tags=["Alerts"])


def _get_user(user_id: int, db: Session) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def _get_alert(alert_id: int, user_id: int, db: Session) -> Alert:
    alert = db.query(Alert).filter(Alert.id == alert_id, Alert.user_id == user_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


@router.post("/", response_model=AlertResponse, status_code=201)
def create_alert(user_id: int, payload: AlertCreate, db: Session = Depends(get_db)):
    _get_user(user_id, db)
    alert = Alert(
        user_id=user_id,
        origin=payload.origin,
        destination=payload.destination,
        trip_type=payload.trip_type,
        threshold_price=payload.threshold_price,
        currency=payload.currency,
        departure_date=payload.departure_date,
        return_date=payload.return_date,
        max_duration_hours=payload.max_duration_hours,
        allowed_airlines=airlines_to_str(payload.allowed_airlines),
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


@router.get("/", response_model=List[AlertResponse])
def list_alerts(user_id: int, db: Session = Depends(get_db)):
    _get_user(user_id, db)
    return db.query(Alert).filter(Alert.user_id == user_id).all()


@router.get("/{alert_id}", response_model=AlertResponse)
def get_alert(user_id: int, alert_id: int, db: Session = Depends(get_db)):
    _get_user(user_id, db)
    return _get_alert(alert_id, user_id, db)


@router.patch("/{alert_id}", response_model=AlertResponse)
def update_alert(user_id: int, alert_id: int, payload: AlertUpdate, db: Session = Depends(get_db)):
    _get_user(user_id, db)
    alert = _get_alert(alert_id, user_id, db)
    if payload.threshold_price is not None:
        alert.threshold_price = payload.threshold_price
    if payload.max_duration_hours is not None:
        alert.max_duration_hours = payload.max_duration_hours
    if payload.allowed_airlines is not None:
        alert.allowed_airlines = airlines_to_str(payload.allowed_airlines)
    if payload.is_active is not None:
        alert.is_active = payload.is_active
    db.commit()
    db.refresh(alert)
    return alert


@router.delete("/{alert_id}", status_code=204)
def delete_alert(user_id: int, alert_id: int, db: Session = Depends(get_db)):
    _get_user(user_id, db)
    alert = _get_alert(alert_id, user_id, db)
    db.delete(alert)
    db.commit()


@router.get("/{alert_id}/prices", response_model=List[PriceSnapshotResponse])
def get_price_history(user_id: int, alert_id: int, db: Session = Depends(get_db)):
    """Return the last 100 scraped prices for this alert's route."""
    _get_user(user_id, db)
    _get_alert(alert_id, user_id, db)
    return (
        db.query(PriceSnapshot)
        .filter(PriceSnapshot.alert_id == alert_id)
        .order_by(PriceSnapshot.fetched_at.desc())
        .limit(100)
        .all()
    )


@router.get("/{alert_id}/notifications", response_model=List[NotificationResponse])
def get_notifications(user_id: int, alert_id: int, db: Session = Depends(get_db)):
    """Return all email notifications sent for this alert."""
    _get_user(user_id, db)
    _get_alert(alert_id, user_id, db)
    return (
        db.query(Notification)
        .filter(Notification.alert_id == alert_id)
        .order_by(Notification.sent_at.desc())
        .all()
    )


@router.post("/{alert_id}/check", status_code=202)
def trigger_manual_check(user_id: int, alert_id: int, db: Session = Depends(get_db)):
    """Manually trigger an immediate price check — useful for testing."""
    from app.workers.celery_worker import check_alert
    _get_user(user_id, db)
    _get_alert(alert_id, user_id, db)
    check_alert.delay(alert_id)
    return {"message": "Price check queued", "alert_id": alert_id}
