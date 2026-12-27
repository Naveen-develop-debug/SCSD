USE smart_car_service;

-- SAMPLE packages for testing. Change names, descriptions and prices to match your team's list.
-- INSERT IGNORE keeps any package that already exists with the same package_id.
INSERT IGNORE INTO service_packages (package_id, package_name, description, price_lkr) VALUES
('BASIC', 'Basic Service', 'Engine oil and oil filter change, fluid top-up and a basic safety check.', 8500.00),
('STANDARD', 'Standard Service', 'Basic Service plus air filter, brake inspection and tyre rotation.', 15000.00),
('FULL', 'Full Service', 'Standard Service plus spark plugs, wheel alignment, battery test and full diagnostics.', 28000.00);
