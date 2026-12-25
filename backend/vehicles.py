from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
import mysql.connector
from db import get_db_connection

router = APIRouter(prefix="/vehicles", tags=["Vehicles"])


class VehicleCreate(BaseModel):
    user_id: int
    make: str = Field(..., min_length=1)
    model: str = Field(..., min_length=1)
    year: int | None = None
    license_plate: str = Field(..., min_length=2)
    mileage: int = Field(..., ge=0, description="Mileage cannot be negative")


class MileageUpdate(BaseModel):
    mileage: int = Field(..., ge=0, description="New mileage cannot be negative")


# 1. Add Vehicle (POST /vehicles)
@router.post("", status_code=status.HTTP_201_CREATED)
def add_vehicle(payload: VehicleCreate):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT id FROM users WHERE id = %s", (payload.user_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="User not found")

        cursor.execute(
            """
            INSERT INTO vehicles (user_id, make, model, year, license_plate, mileage)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                payload.user_id,
                payload.make,
                payload.model,
                payload.year,
                payload.license_plate,
                payload.mileage,
            ),
        )
        conn.commit()
        vehicle_id = cursor.lastrowid

        return {
            "message": "Vehicle added successfully",
            "vehicle": {
                "id": vehicle_id,
                "user_id": payload.user_id,
                "make": payload.make,
                "model": payload.model,
                "year": payload.year,
                "license_plate": payload.license_plate,
                "mileage": payload.mileage,
            },
        }
    except mysql.connector.IntegrityError:
        conn.rollback()
        raise HTTPException(
            status_code=400,
            detail="A vehicle with this license plate already exists",
        )
    finally:
        cursor.close()
        conn.close()


# 2. View Vehicles - My Garage (GET /vehicles?user_id=1)
@router.get("")
def get_vehicles(user_id: int | None = None):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        if user_id is not None:
            cursor.execute(
                "SELECT * FROM vehicles WHERE user_id = %s ORDER BY id DESC",
                (user_id,),
            )
        else:
            cursor.execute("SELECT * FROM vehicles ORDER BY id DESC")

        vehicles = cursor.fetchall()
        return {"count": len(vehicles), "vehicles": vehicles}
    finally:
        cursor.close()
        conn.close()


# View Single Vehicle (GET /vehicles/{vehicle_id})
@router.get("/{vehicle_id}")
def get_vehicle_by_id(vehicle_id: int):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT * FROM vehicles WHERE id = %s", (vehicle_id,))
        vehicle = cursor.fetchone()
        if not vehicle:
            raise HTTPException(status_code=404, detail="Vehicle not found")
        return {"vehicle": vehicle}
    finally:
        cursor.close()
        conn.close()


# 3. Edit Mileage (PATCH /vehicles/{vehicle_id}/mileage)
@router.patch("/{vehicle_id}/mileage")
def update_mileage(vehicle_id: int, payload: MileageUpdate, user_id: int | None = None):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT id, user_id, mileage FROM vehicles WHERE id = %s",
            (vehicle_id,),
        )
        vehicle = cursor.fetchone()
        if not vehicle:
            raise HTTPException(status_code=404, detail="Vehicle not found")

        # A user can only change their own vehicle
        if user_id is not None and vehicle["user_id"] != user_id:
            raise HTTPException(status_code=404, detail="Vehicle not found")

        if payload.mileage < vehicle["mileage"]:
            raise HTTPException(
                status_code=400,
                detail=f"New mileage ({payload.mileage}) cannot be less than current mileage ({vehicle['mileage']})",
            )

        cursor.execute(
            "UPDATE vehicles SET mileage = %s WHERE id = %s",
            (payload.mileage, vehicle_id),
        )
        conn.commit()

        return {
            "message": "Mileage updated successfully",
            "vehicle_id": vehicle_id,
            "new_mileage": payload.mileage,
        }
    finally:
        cursor.close()
        conn.close()


# 4. Delete Vehicle (DELETE /vehicles/{vehicle_id}?user_id=1)
@router.delete("/{vehicle_id}")
def delete_vehicle(vehicle_id: int, user_id: int):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT id, user_id FROM vehicles WHERE id = %s",
            (vehicle_id,),
        )
        vehicle = cursor.fetchone()

        # Same message for "missing" and "belongs to someone else"
        if not vehicle or vehicle["user_id"] != user_id:
            raise HTTPException(status_code=404, detail="Vehicle not found")

        cursor.execute("DELETE FROM vehicles WHERE id = %s", (vehicle_id,))
        conn.commit()

        return {"message": "Vehicle deleted successfully", "vehicle_id": vehicle_id}
    finally:
        cursor.close()
        conn.close()
