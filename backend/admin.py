from typing import Literal, Optional

import mysql.connector
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from auth import require_admin
from db import get_db_connection
from notifications import create_and_push_notification

router = APIRouter(prefix="/admin", tags=["Admin"])


class BookingStatusUpdate(BaseModel):
    status: Literal["PENDING", "CONFIRMED", "CANCELLED"]
    note: Optional[str] = None


@router.get("/stats")
def get_admin_stats(_admin: dict = Depends(require_admin)):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                COUNT(*) AS total_bookings,
                SUM(status = 'PENDING') AS pending_count,
                SUM(status = 'CONFIRMED') AS confirmed_count,
                SUM(status = 'CANCELLED') AS cancelled_count
            FROM bookings
            """
        )
        booking_stats = cursor.fetchone() or {}

        cursor.execute("SELECT COUNT(*) AS total_users FROM users")
        users_row = cursor.fetchone() or {}

        return {
            "total_users": users_row.get("total_users", 0) or 0,
            "total_bookings": booking_stats.get("total_bookings", 0) or 0,
            "pending_count": int(booking_stats.get("pending_count") or 0),
            "confirmed_count": int(booking_stats.get("confirmed_count") or 0),
            "cancelled_count": int(booking_stats.get("cancelled_count") or 0),
        }
    finally:
        cursor.close()
        conn.close()


@router.get("/bookings")
def list_all_bookings(
    status: Optional[str] = Query(None, description="PENDING, CONFIRMED, or CANCELLED"),
    _admin: dict = Depends(require_admin),
):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        base_sql = """
            SELECT
                b.booking_id,
                b.user_id,
                b.package_id,
                b.booking_date,
                b.time_slot,
                b.selection_type,
                b.status,
                u.email AS user_email,
                sp.package_name
            FROM bookings b
            LEFT JOIN users u ON u.id = b.user_id
            LEFT JOIN service_packages sp ON sp.package_id = b.package_id
        """
        params = []
        if status and status.upper() in ("PENDING", "CONFIRMED", "CANCELLED"):
            base_sql += " WHERE b.status = %s"
            params.append(status.upper())

        base_sql += " ORDER BY b.booking_date DESC, b.time_slot DESC"
        cursor.execute(base_sql, tuple(params))
        rows = cursor.fetchall()
        for r in rows:
            if hasattr(r.get("time_slot"), "total_seconds"):
                total = int(r["time_slot"].total_seconds())
                r["time_slot"] = f"{total // 3600:02d}:{(total % 3600) // 60:02d}:{total % 60:02d}"
        return {"bookings": rows}
    finally:
        cursor.close()
        conn.close()


@router.patch("/bookings/{booking_id}/status")
def update_booking_status(
    booking_id: int,
    payload: BookingStatusUpdate,
    _admin: dict = Depends(require_admin),
):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT * FROM bookings WHERE booking_id = %s", (booking_id,))
        booking = cursor.fetchone()
        if not booking:
            raise HTTPException(status_code=404, detail="Booking not found")

        cursor.execute(
            "UPDATE bookings SET status = %s WHERE booking_id = %s",
            (payload.status, booking_id),
        )
        conn.commit()
    except mysql.connector.IntegrityError as error:
        conn.rollback()
        if error.errno == 1062:
            raise HTTPException(
                status_code=409,
                detail="This time slot is already booked",
            )
        raise
    finally:
        cursor.close()
        conn.close()

    msg = f"Your booking (#{booking_id}) status is now {payload.status}."
    if payload.note:
        msg += f" Note: {payload.note}"

    create_and_push_notification(
        user_id=booking["user_id"],
        booking_id=booking_id,
        title=f"Booking {payload.status.title()}",
        message=msg,
        notif_type="status",
        notify_admin=True,
    )

    return {
        "message": "Booking status updated and notification sent",
        "booking_id": booking_id,
        "status": payload.status,
    }
