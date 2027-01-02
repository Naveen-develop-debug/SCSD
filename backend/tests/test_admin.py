from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

from main import app
from auth import get_current_user

client = TestClient(app)


def _mock_db(fetchone_value=None):
    """Fake database connection and cursor for unit testing."""
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = fetchone_value
    mock_conn = MagicMock()
    mock_conn.cursor.return_value = mock_cursor
    return mock_conn, mock_cursor


def teardown_function():
    app.dependency_overrides.clear()


def test_update_status_without_token_returns_unauthorized():
    response = client.patch(
        "/admin/bookings/1/status",
        json={"status": "CONFIRMED"},
    )
    assert response.status_code in (401, 403)


def test_update_status_as_customer_returns_403():
    app.dependency_overrides[get_current_user] = lambda: {
        "id": 2,
        "full_name": "Test Customer",
        "email": "customer@example.com",
        "role": "customer",
        "is_active": True,
    }

    response = client.patch(
        "/admin/bookings/1/status",
        json={"status": "CONFIRMED"},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "Administrator access required"


def test_update_status_as_admin_invalid_status_returns_422():
    app.dependency_overrides[get_current_user] = lambda: {
        "id": 1,
        "full_name": "Admin User",
        "email": "admin@example.com",
        "role": "admin",
        "is_active": True,
    }

    response = client.patch(
        "/admin/bookings/1/status",
        json={"status": "INVALID_STATUS"},
    )
    assert response.status_code == 422


def test_update_status_as_admin_booking_not_found_returns_404():
    app.dependency_overrides[get_current_user] = lambda: {
        "id": 1,
        "full_name": "Admin User",
        "email": "admin@example.com",
        "role": "admin",
        "is_active": True,
    }
    mock_conn, _ = _mock_db(fetchone_value=None)

    with patch("admin.get_db_connection", return_value=mock_conn):
        response = client.patch(
            "/admin/bookings/999/status",
            json={"status": "CONFIRMED"},
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "Booking not found"


def test_update_status_as_admin_success():
    app.dependency_overrides[get_current_user] = lambda: {
        "id": 1,
        "full_name": "Admin User",
        "email": "admin@example.com",
        "role": "admin",
        "is_active": True,
    }
    fake_booking = {
        "booking_id": 10,
        "user_id": 5,
        "status": "PENDING",
    }
    mock_conn, mock_cursor = _mock_db(fetchone_value=fake_booking)

    with (
        patch("admin.get_db_connection", return_value=mock_conn),
        patch("admin.create_and_push_notification") as mock_notify,
    ):
        response = client.patch(
            "/admin/bookings/10/status",
            json={"status": "CONFIRMED", "note": "Service bay 2 assigned"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["booking_id"] == 10
    assert data["status"] == "CONFIRMED"
    assert mock_conn.commit.called
    mock_notify.assert_called_once()