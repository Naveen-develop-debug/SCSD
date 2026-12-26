
-- Create Service Packages table

USE smart_car_service;

CREATE TABLE IF NOT EXISTS service_packages (
    package_id VARCHAR(50) PRIMARY KEY,
    package_name VARCHAR(100) NOT NULL,
    description TEXT,
    price_lkr DECIMAL(10,2) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
