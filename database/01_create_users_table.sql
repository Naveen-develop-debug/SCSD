-- Smart Car Service Booking System
-- Subtask: SCSBS-14 - Create Users database table with password hash

-- 1. Create database if it does not already exist
CREATE DATABASE IF NOT EXISTS smart_car_service
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE smart_car_service;

-- 2. Create users table
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    phone VARCHAR(20) DEFAULT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('customer', 'admin', 'mechanic') DEFAULT 'customer',
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

-- 3. Create an index on email for faster login lookups
CREATE INDEX idx_users_email ON users(email);