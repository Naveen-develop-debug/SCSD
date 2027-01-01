from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.db import get_db

router = APIRouter(prefix="/appointments", tags=["appointments"])

CHANGE_WINDOW = timedelta(hours=24)


class RescheduleRequest(BaseModel):
    booking_date: str  # YYYY-MM-DD
    time_slot: str     # HH:MM or HH:MM:SS


def _slot_datetime(booking_date: str, time_slot: str) -> datetime:
    date_part = str(booking_date)[:10]
    time_part = str(time_slot)[:8]
    if len(time_part) == 5:
        time_part = f"{time_part}:00"
    return datetime.fromisoformat(f"{date_part}T{time_part}")


def _can_modify(row: dict) -> bool:
    status = str(row.get("status") or "").upper()
    if status in {"CANCELLED", "COMPLETED"}:
        return False
    slot_dt = _slot_datetime(str(row["booking_date"]), str(row["time_slot"]))
    return (slot_dt - datetime.now()) >= CHANGE_WINDOW


@router.get("")
def list_appointments(user_id: int = Query(...), db: Session = Depends(get_db)):
    # Adjust column names if your bookings table uses `id` instead of `booking_id`
    rows = db.execute(
        text(
            """
            SELECT booking_id, user_id, package_id, booking_date, time_slot, status
            FROM bookings
            WHERE user_id = :user_id
            ORDER BY booking_date ASC, time_slot ASC
            """
        ),
        {"user_id": user_id},
    ).mappings().all()

    now = datetime.now()
    upcoming = []
    past = []

    for r in rows:
        item = dict(r)
        item["can_modify"] = _can_modify(item)
        status = str(item.get("status") or "").upper()
        slot_dt = _slot_datetime(str(item["booking_date"]), str(item["time_slot"]))
        if status not in {"CANCELLED", "COMPLETED"} and slot_dt >= now:
            upcoming.append(item)
        else:
            past.append(item)

    return {"upcoming": upcoming, "past": past}


@router.patch("/{booking_id}/reschedule")
def reschedule_appointment(
    booking_id: int,
    payload: RescheduleRequest,
    user_id: int = Query(...),
    db: Session = Depends(get_db),
):
    row = db.execute(
        text(
            """
            SELECT booking_id, user_id, booking_date, time_slot, status
            FROM bookings
            WHERE booking_id = :booking_id AND user_id = :user_id
            """
        ),
        {"booking_id": booking_id, "user_id": user_id},
    ).mappings().first()

    if not row:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if not _can_modify(dict(row)):
        raise HTTPException(
            status_code=400,
            detail="Appointments can only be rescheduled at least 24 hours in advance",
        )

    conflict = db.execute(
        text(
            """
            SELECT booking_id
            FROM bookings
            WHERE booking_date = :booking_date
              AND time_slot = :time_slot
              AND status != 'CANCELLED'
              AND booking_id != :booking_id
            """
        ),
        {
            "booking_date": payload.booking_date,
            "time_slot": payload.time_slot,
            "booking_id": booking_id,
        },
    ).first()

    if conflict:
        raise HTTPException(status_code=409, detail="Selected slot is already booked")

    db.execute(
        text(
            """
            UPDATE bookings
            SET booking_date = :booking_date,
                time_slot = :time_slot,
                status = 'PENDING'
            WHERE booking_id = :booking_id AND user_id = :user_id
            """
        ),
        {
            "booking_date": payload.booking_date,
            "time_slot": payload.time_slot,
            "booking_id": booking_id,
            "user_id": user_id,
        },
    )
    db.commit()
    return {"message": "Appointment rescheduled", "booking_id": booking_id}


@router.patch("/{booking_id}/cancel")
def cancel_appointment(
    booking_id: int,
    user_id: int = Query(...),
    db: Session = Depends(get_db),
):
    row = db.execute(
        text(
            """
            SELECT booking_id, user_id, booking_date, time_slot, status
            FROM bookings
            WHERE booking_id = :booking_id AND user_id = :user_id
            """
        ),
        {"booking_id": booking_id, "user_id": user_id},
    ).mappings().first()

    if not row:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if not _can_modify(dict(row)):
        raise HTTPException(
            status_code=400,
            detail="Appointments can only be cancelled at least 24 hours in advance",
        )

    db.execute(
        text(
            """
            UPDATE bookings
            SET status = 'CANCELLED'
            WHERE booking_id = :booking_id AND user_id = :user_id
            """
        ),
        {"booking_id": booking_id, "user_id": user_id},
    )
    db.commit()
    return {"message": "Appointment cancelled", "booking_id": booking_id}
