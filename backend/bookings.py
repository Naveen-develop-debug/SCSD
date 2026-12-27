from datetime import date, time
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field
from db import get_db_connection  # db.py එකේ function නම වෙනස් නම් ඒක දාන්න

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


class BookingCreateRequest(BaseModel):
    user_id: Optional[int] = None
    vehicle_id: Optional[int] = None
    package_id: int = Field(..., gt=0)
    booking_date: date
    slot_time: time
    is_ai_recommended: bool = False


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

        taken = set()
        for r in rows:
            val = r["slot_time"]
            if hasattr(val, "total_seconds"):  # MySQL TIME timedelta ආවොත්
                total = int(val.total_seconds())
                val = time(total // 3600, (total % 3600) // 60, total % 60)
            taken.add(val)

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
