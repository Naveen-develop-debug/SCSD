from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

from main import app
from auth import get_current_user

client = TestClient(app)


def _fake_customer(user_id: int = 5):
    return {
        "id": user_id,
        "full_name": "Test Customer",
        "email": "customer@example.com",
        "role": "customer",
        "is_active": True,
    }


def _mock_db(fetchone_value=None):
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = fetchone_value
    mock_conn = MagicMock()
    mock_conn.cursor.return_value = mock_cursor
    return mock_conn, mock_cursor


def teardown_function():
    app.dependency_overrides.clear()


def test_cancel_more_than_24h_in_advance_succeeds():
    app.dependency_overrides[get_current_user] = lambda: _fake_customer(5)
    future = datetime.now() + timedelta(hours=30)
    booking = {
        "booking_id": 1,
        "user_id": 5,
        "booking_date": future.date(),
        "time_slot": timedelta(hours=future.hour, minutes=future.minute),
        "status": "CONFIRMED",
    }
    mock_conn, mock_cursor = _mock_db(fetchone_value=booking)

    with (
        patch("booking_flow.get_db_connection", return_value=mock_conn),
        patch("booking_flow.create_and_push_notification") as mock_notify,
    ):
        response = client.patch("/bookings/1/cancel?user_id=5")

    assert response.status_code == 200
    assert response.json()["message"] == "Booking cancelled successfully"
    assert mock_conn.commit.called
    mock_notify.assert_called_once()


def test_cancel_within_24h_returns_400():
    app.dependency_overrides[get_current_user] = lambda: _fake_customer(5)
    soon = datetime.now() + timedelta(hours=12)
    booking = {
        "booking_id": 2,
        "user_id": 5,
        "booking_date": soon.date(),
        "time_slot": timedelta(hours=soon.hour, minutes=soon.minute),
        "status": "PENDING",
    }
    mock_conn, _ = _mock_db(fetchone_value=booking)

    with patch("booking_flow.get_db_connection", return_value=mock_conn):
        response = client.patch("/bookings/2/cancel?user_id=5")

    assert response.status_code == 400
    assert response.json()["detail"] == "Cannot cancel within 24 hours"
    assert not mock_conn.commit.called


def test_cancel_past_booking_returns_400():
    app.dependency_overrides[get_current_user] = lambda: _fake_customer(5)
    past = datetime.now() - timedelta(hours=5)
    booking = {
        "booking_id": 3,
        "user_id": 5,
        "booking_date": past.date(),
        "time_slot": timedelta(hours=past.hour, minutes=past.minute),
        "status": "CONFIRMED",
    }
    mock_conn, _ = _mock_db(fetchone_value=booking)

    with patch("booking_flow.get_db_connection", return_value=mock_conn):
        response = client.patch("/bookings/3/cancel?user_id=5")

    assert response.status_code == 400
    assert response.json()["detail"] == "Cannot cancel within 24 hours"


def test_cancel_already_cancelled_booking_returns_400():
    app.dependency_overrides[get_current_user] = lambda: _fake_customer(5)
    future = datetime.now() + timedelta(hours=48)
    booking = {
        "booking_id": 4,
        "user_id": 5,
        "booking_date": future.date(),
        "time_slot": timedelta(hours=future.hour, minutes=future.minute),
        "status": "CANCELLED",
    }
    mock_conn, _ = _mock_db(fetchone_value=booking)

    with patch("booking_flow.get_db_connection", return_value=mock_conn):
        response = client.patch("/bookings/4/cancel?user_id=5")

    assert response.status_code == 400
    assert response.json()["detail"] == "Booking is already cancelled or completed"


def test_cancel_another_users_booking_returns_403():
    app.dependency_overrides[get_current_user] = lambda: _fake_customer(5)

    response = client.patch("/bookings/1/cancel?user_id=99")

    assert response.status_code == 403
    assert response.json()["detail"] == "Cannot modify another user's booking"


def test_delete_endpoint_enforces_24h_rule():
    app.dependency_overrides[get_current_user] = lambda: _fake_customer(5)
    soon = datetime.now() + timedelta(hours=2)
    booking = {
        "booking_id": 6,
        "user_id": 5,
        "booking_date": soon.date(),
        "time_slot": timedelta(hours=soon.hour, minutes=soon.minute),
        "status": "CONFIRMED",
    }
    mock_conn, _ = _mock_db(fetchone_value=booking)

    with patch("booking_flow.get_db_connection", return_value=mock_conn):
        response = client.delete("/bookings/6?user_id=5")

    assert response.status_code == 400
    assert response.json()["detail"] == "Cannot cancel within 24 hours"
