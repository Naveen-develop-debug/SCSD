import asyncio
import json
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from auth import get_current_user, require_customer
from db import get_db_connection

router = APIRouter(prefix="/notifications", tags=["Notifications"])

# In-memory SSE subscribers: key is "user:<id>" or "admin"
_subscribers: Dict[str, List[asyncio.Queue]] = {}


def _publish(channel: str, payload: dict) -> None:
    """Push an event immediately to all connected SSE clients on a channel."""
    queues = _subscribers.get(channel, [])
    dead_queues = []
    for q in queues:
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            dead_queues.append(q)
    for q in dead_queues:
        queues.remove(q)


def create_and_push_notification(
    user_id: int,
    title: str,
    message: str,
    notif_type: str = "booking",
    booking_id: Optional[int] = None,
    notify_admin: bool = True,
) -> dict:
    """Save notification in MySQL and push it in real time to the user (and optionally admin)."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            INSERT INTO notifications (user_id, booking_id, title, message, type)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (user_id, booking_id, title, message, notif_type),
        )
        conn.commit()
        notif_id = cursor.lastrowid
    finally:
        cursor.close()
        conn.close()

    event = {
        "id": notif_id,
        "user_id": user_id,
        "booking_id": booking_id,
        "title": title,
        "message": message,
        "type": notif_type,
        "is_read": False,
        "created_at": datetime.now().isoformat(),
    }

    _publish(f"user:{user_id}", event)
    if notify_admin:
        _publish("admin", event)

    return event


@router.get("")
def list_notifications(
    user_id: int = Query(..., description="Logged-in user ID"),
    limit: int = Query(30, ge=1, le=100),
    customer: dict = Depends(require_customer),
):
    if user_id != customer["id"]:
        raise HTTPException(status_code=403, detail="Cannot view another user's notifications")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT id, user_id, booking_id, title, message, type, is_read, created_at
            FROM notifications
            WHERE user_id = %s
            ORDER BY created_at DESC
            LIMIT %s
            """,
            (user_id, limit),
        )
        rows = cursor.fetchall()
        unread_count = sum(1 for r in rows if not r["is_read"])
        return {"notifications": rows, "unread_count": unread_count}
    finally:
        cursor.close()
        conn.close()


@router.patch("/{notification_id}/read")
def mark_as_read(
    notification_id: int,
    user_id: int = Query(...),
    customer: dict = Depends(require_customer),
):
    if user_id != customer["id"]:
        raise HTTPException(status_code=403, detail="Cannot modify another user's notifications")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "UPDATE notifications SET is_read = TRUE WHERE id = %s AND user_id = %s",
            (notification_id, user_id),
        )
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Notification not found")
        return {"message": "Notification marked as read"}
    finally:
        cursor.close()
        conn.close()


@router.patch("/read-all")
def mark_all_as_read(
    user_id: int = Query(...),
    customer: dict = Depends(require_customer),
):
    if user_id != customer["id"]:
        raise HTTPException(status_code=403, detail="Cannot modify another user's notifications")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "UPDATE notifications SET is_read = TRUE WHERE user_id = %s AND is_read = FALSE",
            (user_id,),
        )
        conn.commit()
        return {"message": "All notifications marked as read", "updated": cursor.rowcount}
    finally:
        cursor.close()
        conn.close()


@router.get("/stream")
async def stream_notifications(
    channel: str = Query(..., description="Use 'admin' or 'user:<id>'"),
    current_user: dict = Depends(get_current_user),
):
    """Real-time Server-Sent Events (SSE) stream."""
    if channel == "admin":
        if current_user["role"] != "admin":
            raise HTTPException(status_code=403, detail="Administrator access required")
    elif current_user["role"] == "customer" and channel == f"user:{current_user['id']}":
        pass
    else:
        raise HTTPException(status_code=403, detail="Cannot access this notification stream")

    queue: asyncio.Queue = asyncio.Queue(maxsize=50)
    _subscribers.setdefault(channel, []).append(queue)

    async def event_generator():
        try:
            yield f"data: {json.dumps({'type': 'connected', 'channel': channel})}\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=25.0)
                    yield f"data: {json.dumps(event, default=str)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            if channel in _subscribers and queue in _subscribers[channel]:
                _subscribers[channel].remove(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
