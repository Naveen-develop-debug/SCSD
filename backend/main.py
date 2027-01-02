from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel, EmailStr
import mysql.connector
from db import get_db_connection
from auth import (
    ALGORITHM,
    SECRET_KEY,
    create_access_token,
    hash_password,
    verify_password,
)

app = FastAPI(title="Smart Car Service Booking System - Auth API")
bearer_scheme = HTTPBearer(auto_error=False)

class RegisterRequest(BaseModel):
    full_name: str
    email: EmailStr
    phone: str | None = None
    password: str

class LoginRequest(BaseModel):
    email: EmailStr
    password: str


def get_current_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> int:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except (JWTError, KeyError, TypeError, ValueError):
        raise unauthorized
    return user_id


@app.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT id FROM users WHERE email = %s", (payload.email,))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail="Email already registered")

        hashed_pw = hash_password(payload.password)

        cursor.execute(
            """
            INSERT INTO users (full_name, email, phone, password_hash, role, is_active)
            VALUES (%s, %s, %s, %s, 'customer', TRUE)
            """,
            (payload.full_name, payload.email, payload.phone, hashed_pw),
        )
        conn.commit()
        user_id = cursor.lastrowid

        return {
            "message": "User registered successfully",
            "user": {
                "id": user_id,
                "full_name": payload.full_name,
                "email": payload.email,
                "role": "customer",
            },
        }
    finally:
        cursor.close()
        conn.close()


@app.get("/api/notifications/poll")
def poll_notifications(
    since: datetime | None = None,
    user_id: int = Depends(get_current_user_id),
):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SET time_zone = '+00:00'")
        cursor.execute("SELECT is_active FROM users WHERE id = %s", (user_id,))
        user = cursor.fetchone()
        if not user or not user["is_active"]:
            raise HTTPException(status_code=403, detail="Account is inactive or unavailable")

        poll_cursor = datetime.now(timezone.utc)
        if since is None:
            cursor.execute(
                """
                SELECT id, title, message, notification_type AS type, is_read, read_at, created_at
                FROM notifications
                WHERE user_id = %s
                ORDER BY created_at ASC, id ASC
                """,
                (user_id,),
            )
        else:
            since_utc = since.astimezone(timezone.utc).replace(tzinfo=None) if since.tzinfo else since
            cursor.execute(
                """
                SELECT id, title, message, notification_type AS type, is_read, read_at, created_at
                FROM notifications
                WHERE user_id = %s AND created_at > %s
                ORDER BY created_at ASC, id ASC
                """,
                (user_id, since_utc),
            )
        notifications = cursor.fetchall()

        cursor.execute(
            "SELECT COUNT(*) AS unread_count FROM notifications WHERE user_id = %s AND is_read = FALSE",
            (user_id,),
        )
        unread_count = cursor.fetchone()["unread_count"]

        return {
            "notifications": notifications,
            "cursor": poll_cursor,
            "unread_count": unread_count,
        }
    finally:
        cursor.close()
        conn.close()

@app.post("/login")
def login(payload: LoginRequest):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT id, full_name, email, password_hash, role, is_active FROM users WHERE email = %s",
            (payload.email,),
        )
        user = cursor.fetchone()

        if not user or not verify_password(payload.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid email or password")

        if not user["is_active"]:
            raise HTTPException(status_code=403, detail="Account is inactive")

        token = create_access_token({"sub": str(user["id"]), "role": user["role"]})
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {
                "id": user["id"],
                "full_name": user["full_name"],
                "email": user["email"],
                "role": user["role"],
            },
        }
    finally:
        cursor.close()
        conn.close()
