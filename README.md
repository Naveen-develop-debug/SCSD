# Smart Car Service Booking System

A small web application for customers to browse service packages, book workshop time slots, and manage appointments. Administrators can review bookings, update their status, and view live activity.

## Features

- Customer registration and sign-in
- Service package and time-slot browsing
- Booking, rescheduling, and cancellation
- Customer notifications with a live update feed
- Admin booking management and activity feed
- Role-based access: customers use customer pages; admins use the admin dashboard

## Requirements

- Windows 10/11
- Python 3.12 or 3.13 recommended
- MySQL Server (local or reachable from this machine)
- A browser with JavaScript enabled

## Setup

### 1. Create a Python environment

Run these commands from the repository root in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
```

If PowerShell blocks activation, allow it for the current terminal only, then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 2. Create and seed the MySQL database

In MySQL Workbench, open and execute each script in this order:

1. `database\01_create_users_table.sql`
2. `database\02_create_service_packages_table.sql`
3. `database\03_create_bookings_table.sql`
4. `database\04_seed_service_packages.sql`
5. `database\05_create_notifications_table.sql`

The default connection is `localhost:3306`, user `root`, empty password, database `smart_car_service`. If your MySQL settings differ, set the connection variables in the backend terminal before starting the API:

```powershell
$env:MYSQL_HOST = "localhost"
$env:MYSQL_PORT = "3306"
$env:MYSQL_USER = "root"
$env:MYSQL_PASSWORD = "your-local-mysql-password"
$env:MYSQL_DATABASE = "smart_car_service"
$env:JWT_SECRET_KEY = "set-a-long-private-random-value"
```

Keep the JWT secret private and do not commit it. The backend creates a temporary secret if `JWT_SECRET_KEY` is omitted; sessions then become invalid when the backend restarts.

### 3. Start the backend

In the terminal with the virtual environment active:

```powershell
Set-Location .\backend
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

The interactive API reference is available at http://127.0.0.1:8000/docs.

### 4. Start the website

Open a second PowerShell terminal, go to the repository root, and run:

```powershell
python -m http.server 8080 --bind 127.0.0.1
```

Open http://127.0.0.1:8080/ in your browser. The customer sign-in and registration page is `index.html`.

## Using the application

1. Register a customer account or sign in.
2. From **My Bookings**, use **Book a Service** to choose a package, date, and available time.
3. Use the notification bell to review notifications and mark them read.
4. Manage eligible appointments from **My Bookings**.

New registrations receive the `customer` role. To provision an administrator, use a trusted MySQL account to update the role of the intended account after registration:

```sql
UPDATE users
SET role = 'admin'
WHERE email = 'admin@example.com';
```

Sign out and sign back in after changing an account's role so the browser receives a token for the current role.

## Page navigation

- Customer pages share **My Bookings**, **Book a Service**, the notification bell, and **Logout**. The current page is highlighted.
- Admins use **Admin Dashboard** and its live activity feed. Customer pages and customer-specific APIs deny admin accounts.
- Opening `dashboard.html` or `book-service.html` directly requires a signed-in customer account.

## Project layout

```text
SCSD/
├── backend/       FastAPI app, authentication, booking and notification routes
├── database/      MySQL schema and sample service packages
├── frontend/js/   Client-side validation
├── index.html     Sign-in and registration
├── dashboard.html Customer bookings and notifications
├── book-service.html Service booking
└── admin-dashboard.html Admin booking management
```

## Troubleshooting

- **Cannot connect to backend:** confirm Uvicorn is running at `127.0.0.1:8000`.
- **Database connection error:** check that MySQL is running and that `MYSQL_*` settings match your local server.
- **Port already in use:** stop the application using port `8000` or `8080`, or choose an unused port and update the frontend API URL/CORS configuration as needed.
- **Admin page redirects to sign-in:** sign in with an account whose database role is `admin`.
- **Role change does not take effect:** sign out and sign in again to refresh the role token.
