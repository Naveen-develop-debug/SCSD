from datetime import date, datetime, timedelta
from typing import Literal

import mysql.connector
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel

from db import get_db_connection

router = APIRouter(tags=["Booking flow"])

# ---- Slot settings: change these to match the garage's working hours ----
OPEN_HOUR = 8            # first slot starts at 08:00
CLOSE_HOUR = 17          # last slot ends at 17:00
SLOT_MINUTES = 60
CLOSED_WEEKDAYS: set[int] = set()   # Monday=0 ... Sunday=6, e.g. {6} to close Sundays
MAX_DAYS_AHEAD = 60


class BookingCreate(BaseModel):
    user_id: int
    package_id: str
    booking_date: date
    time_slot: str                      # "HH:MM", must be one of the slots from GET /slots
    selection_type: Literal["AI_RECOMMENDED", "STANDARD"] = "STANDARD"


def _all_slots() -> list[str]:
    slots = []
    minutes = OPEN_HOUR * 60
    while minutes + SLOT_MINUTES <= CLOSE_HOUR * 60:
        slots.append(f"{minutes // 60:02d}:{minutes % 60:02d}")
        minutes += SLOT_MINUTES
    return slots


def _check_date(day: date) -> None:
    today = date.today()
    if day < today:
        raise HTTPException(status_code=400, detail="Date cannot be in the past")
    if day > today + timedelta(days=MAX_DAYS_AHEAD):
        raise HTTPException(
            status_code=400,
            detail=f"Bookings can only be made up to {MAX_DAYS_AHEAD} days ahead",
        )


def _slot_datetime(day: date, slot: str) -> datetime:
    hours, minutes = slot.split(":")
    return datetime.combine(day, datetime.min.time()).replace(
        hour=int(hours), minute=int(minutes)
    )


def _booked_slots(cursor, day: date) -> set[str]:
    cursor.execute(
        """
        SELECT time_slot FROM bookings
        WHERE booking_date = %s AND status IN ('PENDING', 'CONFIRMED')
        """,
        (day,),
    )
    booked = set()
    for row in cursor.fetchall():
        value = row["time_slot"]
        if isinstance(value, timedelta):          # mysql-connector returns TIME as timedelta
            seconds = int(value.total_seconds())
            booked.add(f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}")
        else:
            booked.add(value.strftime("%H:%M"))
    return booked


# 1. Service packages (GET /packages)
@router.get("/packages")
def get_packages():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT package_id, package_name, description, price_lkr
            FROM service_packages
            WHERE is_active = TRUE
            ORDER BY price_lkr
            """
        )
        return {"packages": cursor.fetchall()}
    finally:
        cursor.close()
        conn.close()


# 2. Time slots for one day (GET /slots?date=2026-12-30)
@router.get("/slots")
def get_slots(day: date = Query(..., alias="date")):
    _check_date(day)

    if day.weekday() in CLOSED_WEEKDAYS:
        return {"date": day, "slots": []}

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        booked = _booked_slots(cursor, day)
        now = datetime.now()
        slots = [
            {
                "time": slot,
                "available": slot not in booked and _slot_datetime(day, slot) > now,
            }
            for slot in _all_slots()
        ]
        return {"date": day, "slots": slots}
    finally:
        cursor.close()
        conn.close()


# 3. Create booking (POST /bookings)
@router.post("/bookings", status_code=status.HTTP_201_CREATED)
def create_booking(payload: BookingCreate):
    _check_date(payload.booking_date)

    if payload.booking_date.weekday() in CLOSED_WEEKDAYS:
        raise HTTPException(status_code=400, detail="The garage is closed on this day")
    if payload.time_slot not in _all_slots():
        raise HTTPException(status_code=400, detail="Invalid time slot")
    if _slot_datetime(payload.booking_date, payload.time_slot) <= datetime.now():
        raise HTTPException(status_code=400, detail="This time slot has already passed")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT id FROM users WHERE id = %s", (payload.user_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="User not found")

        cursor.execute(
            "SELECT package_id FROM service_packages WHERE package_id = %s AND is_active = TRUE",
            (payload.package_id,),
        )
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Service package not found")

        try:
            cursor.execute(
                """
                INSERT INTO bookings (user_id, package_id, booking_date, time_slot, selection_type)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    payload.user_id,
                    payload.package_id,
                    payload.booking_date,
                    payload.time_slot + ":00",
                    payload.selection_type,
                ),
            )
            conn.commit()
        except mysql.connector.IntegrityError as error:
            conn.rollback()
            if error.errno == 1062:   # UNIQUE (active_booking_date, active_booking_time)
                raise HTTPException(
                    status_code=409,
                    detail="This time slot was just booked by someone else. Please choose another slot.",
                )
            raise HTTPException(status_code=400, detail="Could not create the booking")

        return {
            "message": "Booking created successfully",
            "booking": {
                "booking_id": cursor.lastrowid,
                "user_id": payload.user_id,
                "package_id": payload.package_id,
                "booking_date": payload.booking_date,
                "time_slot": payload.time_slot,
                "selection_type": payload.selection_type,
                "status": "PENDING",
            },
        }
    finally:
        cursor.close()
        conn.close()
