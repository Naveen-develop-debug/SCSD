from datetime import date, datetime, time, timedelta
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field
from db import get_db_connection

router = APIRouter(prefix="/bookings", tags=["Bookings"])

WORKSHOP_SLOTS = [
    time(8, 0),
    time(9, 0),
    time(10, 0),
    time(11, 0),
    time(13, 0),
    time(14, 0),
    time(15, 0),
    time(16, 0),
]

CUTOFF = timedelta(hours=24)


class BookingCreateRequest(BaseModel):
    user_id: Optional[int] = None
    vehicle_id: Optional[int] = None
    package_id: int = Field(..., gt=0)
    booking_date: date
    slot_time: time
    is_ai_recommended: bool = False


class BookingRescheduleRequest(BaseModel):
    user_id: Optional[int] = None
    booking_date: date
    slot_time: time


def _to_time(val) -> time:
    if hasattr(val, "total_seconds"):
        total = int(val.total_seconds())
        return time(total // 3600, (total % 3600) // 60, total % 60)
    return val


def _check_24h_cutoff(booking_date: date, slot_time) -> None:
    scheduled = datetime.combine(booking_date, _to_time(slot_time))
    if scheduled - datetime.now() < CUTOFF:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bookings can only be rescheduled or cancelled at least 24 hours in advance.",
        )


@router.get("/slots")
def get_available_slots(
    booking_date: date = Query(..., alias="date"),
    package_id: int = Query(..., gt=0),
):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT id, name, duration_minutes FROM service_packages WHERE id = %s",
            (package_id,),
        )
        pkg = cursor.fetchone()
        if not pkg:
            raise HTTPException(status_code=404, detail="Service package not found")

        cursor.execute(
            """
            SELECT slot_time
            FROM bookings
            WHERE booking_date = %s
              AND status IN ('PENDING', 'CONFIRMED')
            """,
            (booking_date,),
        )
        rows = cursor.fetchall()

        taken = {_to_time(r["slot_time"]) for r in rows}

        slots = [
            {
                "time": s.strftime("%H:%M:%S"),
                "available": s not in taken,
            }
            for s in WORKSHOP_SLOTS
        ]

        return {
            "date": booking_date.isoformat(),
            "package_id": package_id,
            "package_name": pkg["name"],
            "slots": slots,
        }
    finally:
        cursor.close()
        conn.close()


@router.post("", status_code=status.HTTP_201_CREATED)
def create_booking(payload: BookingCreateRequest):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()

        cursor.execute(
            "SELECT id, name, price FROM service_packages WHERE id = %s",
            (payload.package_id,),
        )
        pkg = cursor.fetchone()
        if not pkg:
            conn.rollback()
            raise HTTPException(status_code=404, detail="Service package not found")

        # Transaction එක ඇතුළේ lock කරලා double-booking වළක්වනවා
        cursor.execute(
            """
            SELECT id
            FROM bookings
            WHERE booking_date = %s
              AND slot_time = %s
              AND status IN ('PENDING', 'CONFIRMED')
            FOR UPDATE
            """,
            (payload.booking_date, payload.slot_time.strftime("%H:%M:%S")),
        )
        if cursor.fetchone():
            conn.rollback()
            raise HTTPException(
                status_code=409,
                detail="Time slot is already booked. Please select another slot.",
            )

        cursor.execute(
            """
            INSERT INTO bookings (
                user_id, vehicle_id, package_id, booking_date, slot_time, status, is_ai_recommended
            )
            VALUES (%s, %s, %s, %s, %s, 'CONFIRMED', %s)
            """,
            (
                payload.user_id,
                payload.vehicle_id,
                payload.package_id,
                payload.booking_date,
                payload.slot_time.strftime("%H:%M:%S"),
                int(payload.is_ai_recommended),
            ),
        )
        booking_id = cursor.lastrowid
        conn.commit()

        return {
            "message": "Booking confirmed",
            "booking": {
                "id": booking_id,
                "package_id": payload.package_id,
                "package_name": pkg["name"],
                "booking_date": payload.booking_date.isoformat(),
                "slot_time": payload.slot_time.strftime("%H:%M:%S"),
                "status": "CONFIRMED",
                "is_ai_recommended": payload.is_ai_recommended,
            },
        }
    except HTTPException:
        raise
    except Exception as exc:
        conn.rollback()
        if getattr(exc, "errno", None) == 1062:  # Unique constraint (ER_DUP_ENTRY)
            raise HTTPException(
                status_code=409,
                detail="Time slot is already booked (unique constraint).",
            )
        raise HTTPException(status_code=500, detail=f"Failed to create booking: {exc}")
    finally:
        cursor.close()
        conn.close()


@router.patch("/{booking_id}")
def reschedule_booking(booking_id: int, payload: BookingRescheduleRequest):
    if payload.slot_time not in WORKSHOP_SLOTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected time slot is not a valid workshop slot.",
        )

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()

        if payload.user_id is not None:
            cursor.execute(
                "SELECT * FROM bookings WHERE id = %s AND user_id = %s FOR UPDATE",
                (booking_id, payload.user_id),
            )
        else:
            cursor.execute(
                "SELECT * FROM bookings WHERE id = %s FOR UPDATE",
                (booking_id,),
            )

        booking = cursor.fetchone()
        if not booking:
            conn.rollback()
            raise HTTPException(status_code=404, detail="Booking not found.")

        if booking["status"] not in ("PENDING", "CONFIRMED"):
            conn.rollback()
            raise HTTPException(
                status_code=409,
                detail=f"Booking with status '{booking['status']}' cannot be rescheduled.",
            )

        _check_24h_cutoff(booking["booking_date"], booking["slot_time"])

        # අලුත් slot එක වෙන කෙනෙක් අරගෙනද බලනවා
        cursor.execute(
            """
            SELECT id
            FROM bookings
            WHERE booking_date = %s
              AND slot_time = %s
              AND status IN ('PENDING', 'CONFIRMED')
              AND id != %s
            FOR UPDATE
            """,
            (
                payload.booking_date,
                payload.slot_time.strftime("%H:%M:%S"),
                booking_id,
            ),
        )
        if cursor.fetchone():
            conn.rollback()
            raise HTTPException(
                status_code=409,
                detail="Selected time slot is already booked. Please choose another slot.",
            )

        cursor.execute(
            """
            UPDATE bookings
            SET booking_date = %s, slot_time = %s
            WHERE id = %s
            """,
            (
                payload.booking_date,
                payload.slot_time.strftime("%H:%M:%S"),
                booking_id,
            ),
        )
        conn.commit()

        return {
            "message": "Booking rescheduled successfully",
            "booking": {
                "id": booking_id,
                "booking_date": payload.booking_date.isoformat(),
                "slot_time": payload.slot_time.strftime("%H:%M:%S"),
                "status": booking["status"],
            },
        }
    except HTTPException:
        raise
    except Exception as exc:
        conn.rollback()
        if getattr(exc, "errno", None) == 1062:
            raise HTTPException(
                status_code=409,
                detail="Time slot is already booked (unique constraint).",
            )
        raise HTTPException(status_code=500, detail=f"Failed to reschedule booking: {exc}")
    finally:
        cursor.close()
        conn.close()


@router.delete("/{booking_id}", status_code=status.HTTP_200_OK)
def cancel_booking(
    booking_id: int,
    user_id: Optional[int] = Query(default=None),
):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()

        if user_id is not None:
            cursor.execute(
                "SELECT * FROM bookings WHERE id = %s AND user_id = %s FOR UPDATE",
                (booking_id, user_id),
            )
        else:
            cursor.execute(
                "SELECT * FROM bookings WHERE id = %s FOR UPDATE",
                (booking_id,),
            )

        booking = cursor.fetchone()
        if not booking:
            conn.rollback()
            raise HTTPException(status_code=404, detail="Booking not found.")

        if booking["status"] == "CANCELLED":
            conn.rollback()
            return {
                "message": "Booking is already cancelled",
                "booking": {"id": booking_id, "status": "CANCELLED"},
            }

        if booking["status"] not in ("PENDING", "CONFIRMED"):
            conn.rollback()
            raise HTTPException(
                status_code=409,
                detail=f"Booking with status '{booking['status']}' cannot be cancelled.",
            )

        _check_24h_cutoff(booking["booking_date"], booking["slot_time"])

        cursor.execute(
            "UPDATE bookings SET status = 'CANCELLED' WHERE id = %s",
            (booking_id,),
        )
        conn.commit()

        return {
            "message": "Booking cancelled successfully",
            "booking": {
                "id": booking_id,
                "status": "CANCELLED",
            },
        }
    except HTTPException:
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to cancel booking: {exc}")
    finally:
        cursor.close()
        conn.close()