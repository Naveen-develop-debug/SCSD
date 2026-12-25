from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
<<<<<<< HEAD
from pydantic import BaseModel, EmailStr
=======
from pydantic import BaseModel, EmailStr, Field
>>>>>>> be48405a65d402b4211074f9e43f43c4efef43b1
import mysql.connector
from pathlib import Path

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv

from db import get_db_connection
from auth import hash_password, verify_password, create_access_token
from recommendations.router import router as recommendations_router

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

app = FastAPI(title="Smart Car Service Booking System")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(recommendations_router, prefix="/api")
app.mount(
    "/assets",
    StaticFiles(directory=Path(__file__).resolve().parents[1] / "frontend"),
    name="frontend",
)


@app.get("/booking", include_in_schema=False)
def booking_page():
    return FileResponse(
        Path(__file__).resolve().parents[1] / "frontend" / "booking.html"
    )

from vehicles import router as vehicles_router

app.include_router(vehicles_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2)
    email: EmailStr
    phone: str | None = None
    password: str = Field(..., min_length=8, description="Password must be at least 8 characters long")

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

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