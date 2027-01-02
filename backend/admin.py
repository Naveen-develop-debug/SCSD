from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from auth import require_admin
from db import get_db_connection
from notifications import create_and_push_notification

router = APIRouter(prefix="/admin", tags=["Admin"])


class BookingStatusUpdate(BaseModel):
    status: Literal["PENDING", "CONFIRMED", "CANCELLED"]
    note: Optional[str] = None


def _format_time_slot(value) -> str:
    if hasattr(value, "total_seconds"):
        total = int(value.total_seconds())
        return f"{total // 3600:02d}:{(total % 3600) // 60:02d}:{total % 60:02d}"
    return str(value or "")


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
            "total_users": int(users_row.get("total_users") or 0),
            "total_bookings": int(booking_stats.get("total_bookings") or 0),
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
    search: Optional[str] = Query(None, description="Search by customer, email, package, or ID"),
    user_id: Optional[int] = Query(None, description="Filter bookings for a single customer"),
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
                b.created_at,
                u.full_name AS user_name,
                u.email AS user_email,
                u.phone AS user_phone,
                sp.package_name,
                sp.price_lkr
            FROM bookings b
            LEFT JOIN users u ON u.id = b.user_id
            LEFT JOIN service_packages sp ON sp.package_id = b.package_id
            WHERE 1=1
        """
        params = []

        if status and status.upper() in ("PENDING", "CONFIRMED", "CANCELLED"):
            base_sql += " AND b.status = %s"
            params.append(status.upper())

        if user_id is not None:
            base_sql += " AND b.user_id = %s"
            params.append(user_id)

        if search and search.strip():
            term = f"%{search.strip()}%"
            base_sql += """
                AND (
                    CAST(b.booking_id AS CHAR) LIKE %s
                    OR COALESCE(u.full_name, '') LIKE %s
                    OR COALESCE(u.email, '') LIKE %s
                    OR COALESCE(sp.package_name, b.package_id) LIKE %s
                )
            """
            params.extend([term, term, term, term])

        base_sql += " ORDER BY b.booking_date DESC, b.time_slot DESC, b.booking_id DESC"
        cursor.execute(base_sql, tuple(params))
        rows = cursor.fetchall()
        for r in rows:
            r["time_slot"] = _format_time_slot(r.get("time_slot"))
            if r.get("booking_date") is not None:
                r["booking_date"] = str(r["booking_date"])
            if r.get("created_at") is not None:
                r["created_at"] = str(r["created_at"])
        return {"bookings": rows}
    finally:
        cursor.close()
        conn.close()


@router.get("/customers")
def list_customers_overview(
    search: Optional[str] = Query(None, description="Search by name, email, or phone"),
    _admin: dict = Depends(require_admin),
):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        sql = """
            SELECT
                u.id,
                u.full_name,
                u.email,
                u.phone,
                u.role,
                u.is_active,
                u.created_at,
                COUNT(b.booking_id) AS total_bookings,
                COALESCE(SUM(b.status = 'PENDING'), 0) AS pending_count,
                COALESCE(SUM(b.status = 'CONFIRMED'), 0) AS confirmed_count,
                COALESCE(SUM(b.status = 'CANCELLED'), 0) AS cancelled_count,
                COALESCE(SUM(CASE WHEN b.status != 'CANCELLED' THEN sp.price_lkr ELSE 0 END), 0) AS total_spend_lkr,
                MAX(b.booking_date) AS last_booking_date
            FROM users u
            LEFT JOIN bookings b ON b.user_id = u.id
            LEFT JOIN service_packages sp ON sp.package_id = b.package_id
            WHERE u.role = 'customer'
        """
        params = []
        if search and search.strip():
            term = f"%{search.strip()}%"
            sql += """
                AND (
                    u.full_name LIKE %s
                    OR u.email LIKE %s
                    OR COALESCE(u.phone, '') LIKE %s
                )
            """
            params.extend([term, term, term])

        sql += """
            GROUP BY u.id, u.full_name, u.email, u.phone, u.role, u.is_active, u.created_at
            ORDER BY total_bookings DESC, u.created_at DESC
        """
        cursor.execute(sql, tuple(params))
        rows = cursor.fetchall()
        for r in rows:
            r["is_active"] = bool(r.get("is_active"))
            r["total_bookings"] = int(r.get("total_bookings") or 0)
            r["pending_count"] = int(r.get("pending_count") or 0)
            r["confirmed_count"] = int(r.get("confirmed_count") or 0)
            r["cancelled_count"] = int(r.get("cancelled_count") or 0)
            r["total_spend_lkr"] = float(r.get("total_spend_lkr") or 0)
            if r.get("last_booking_date") is not None:
                r["last_booking_date"] = str(r["last_booking_date"])
            if r.get("created_at") is not None:
                r["created_at"] = str(r["created_at"])

        return {"customers": rows}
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
