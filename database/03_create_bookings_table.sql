
USE smart_car_service;

CREATE TABLE IF NOT EXISTS bookings (
    booking_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    package_id VARCHAR(50) NOT NULL,
    booking_date DATE NOT NULL,
    time_slot TIME NOT NULL,
    selection_type ENUM('AI_RECOMMENDED', 'STANDARD') NOT NULL,
    status ENUM('PENDING', 'CONFIRMED', 'CANCELLED') DEFAULT 'PENDING',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    active_booking_date DATE
        GENERATED ALWAYS AS (
            CASE WHEN status IN ('PENDING', 'CONFIRMED')
            THEN booking_date ELSE NULL END
        ) STORED,

    active_booking_time TIME
        GENERATED ALWAYS AS (
            CASE WHEN status IN ('PENDING', 'CONFIRMED')
            THEN time_slot ELSE NULL END
        ) STORED,

    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (package_id) REFERENCES service_packages(package_id),

    UNIQUE (active_booking_date, active_booking_time)
);
