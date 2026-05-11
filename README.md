# Swacchagrahi Complaint Resolution Platform

Swacchagrahi is a role-based complaint resolution web application for citizens, students, city administrators, university administrators, and higher authorities. It provides separate portals for public city complaints, Audisankara University campus complaints, and administrator workflows.

The application is built with Flask, SQLite, Bootstrap, and Flask-Mail. It is ready for demo deployment on Render using Gunicorn.

## Table of Contents

- [Problem Statement](#problem-statement)
- [Solution Overview](#solution-overview)
- [Portal-Based Workflow](#portal-based-workflow)
- [Roles and Access](#roles-and-access)
- [Feature List](#feature-list)
- [User Journeys](#user-journeys)
- [Admin Creation Workflow](#admin-creation-workflow)
- [Complaint Lifecycle](#complaint-lifecycle)
- [Priority Logic](#priority-logic)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Database Schema](#database-schema)
- [Local Setup](#local-setup)
- [Environment Variables](#environment-variables)
- [Render Deployment](#render-deployment)
- [Route Documentation](#route-documentation)
- [Known Limitations](#known-limitations)
- [Future Enhancements](#future-enhancements)

## Problem Statement

Citizens and students often report civic or campus issues informally, making it difficult for administrators to track, prioritize, update, and resolve complaints transparently.

Swacchagrahi solves this by giving each user type a clear workflow:

- Citizens report city/public issues.
- Students report Audisankara University campus issues.
- City admins handle city complaints.
- University admins handle campus complaints.
- Super admins manage roles and monitor the complete platform.

## Solution Overview

The platform separates users by portal and role instead of sending everyone through one confusing dashboard.

```text
Home Page
   |
   |-- Citizen Portal
   |      Report and track city/public complaints
   |
   |-- Student Portal
   |      Report and track Audisankara University complaints
   |
   `-- Admin Portal
          Secure access for admins and higher authorities
```

Core idea:

```text
Users submit complaints.
Admins update and resolve complaints.
Super admins manage access and monitor the system.
```

## Portal-Based Workflow

### Citizen Portal

Used by public users who want to report city issues.

Examples:

- Garbage issue
- Road damage
- Drainage overflow
- Streetlight issue
- Water supply problem

### Student Portal

Used by Audisankara University students who want to report campus issues.

Examples:

- Hostel issue
- Classroom maintenance issue
- Lab facility problem
- Campus cleanliness issue
- Canteen or water issue

### Admin Portal

Used by approved administrators only.

Admin types:

- City Admin
- University Admin
- Super Admin

## Roles and Access

| Role | Entry Portal | Dashboard | Access |
| --- | --- | --- | --- |
| Citizen | Citizen Portal | Citizen Dashboard | Own city complaints |
| Student | Student Portal | Student Dashboard | Own Audisankara University complaints |
| City Admin | Admin Portal | City Admin Dashboard | All city complaints |
| University Admin | Admin Portal | Audisankara University Admin Dashboard | All university complaints |
| Super Admin | Admin Portal | Executive Dashboard | All complaints and user role management |

## Feature List

- Three visible portals: Citizen, Student, and Admin.
- Role-based dashboards.
- Citizen and student account registration.
- First-time super admin setup.
- Super admin user role management.
- Complaint submission with title, location, description, severity, and optional image proof.
- Image upload validation by file extension.
- Complaint reference ID generation.
- Complaint dashboard with search and filters.
- Complaint detail page.
- Admin status update and admin note.
- Statuses: Pending, In Progress, Resolved, Rejected.
- Priority score based on severity and complaint age.
- Optional email notification when a complaint is marked as Resolved.
- Render health check endpoint at `/health`.
- Gunicorn-based production start command.

## User Journeys

### Citizen Journey

```text
Citizen opens the app
      |
Clicks Citizen Portal
      |
Registers or logs in
      |
Citizen Dashboard opens
      |
Submits city complaint
      |
Complaint appears in City Admin Dashboard
      |
Admin updates status and note
      |
Citizen tracks progress
```

### Student Journey

```text
Student opens the app
      |
Clicks Student Portal
      |
Registers or logs in
      |
Student Dashboard opens
      |
Submits Audisankara University complaint
      |
Complaint appears in University Admin Dashboard
      |
Admin updates status and note
      |
Student tracks progress
```

### Admin Journey

```text
Admin opens the app
      |
Clicks Admin Portal
      |
Logs in with approved admin account
      |
System checks admin role
      |
Correct admin dashboard opens
      |
Admin reviews complaints
      |
Admin updates status and note
      |
Reporter sees the update
```

### Super Admin Journey

```text
Super admin opens Admin Portal
      |
Logs in
      |
Executive Dashboard opens
      |
Opens User Management
      |
Assigns user roles
      |
Monitors city and university complaint flow
```

## Admin Creation Workflow

The app includes a smooth first-admin setup so admin access is not hidden.

### Method 1: Setup from UI

If no admin exists:

```text
/admin
```

The Admin Portal shows:

```text
Create first super admin
```

After the first super admin is created, this setup flow is automatically disabled.

### Method 2: Setup from Render Environment Variables

Set these variables in Render:

```text
SUPER_ADMIN_NAME=Super Admin
SUPER_ADMIN_EMAIL=admin@example.com
SUPER_ADMIN_PASSWORD=change-this-password
```

When the app starts, it creates or updates this account as `super_admin`.

After login, the super admin can open:

```text
/users
```

From there, roles can be assigned through the UI.

## Complaint Lifecycle

Current statuses:

```text
Pending -> In Progress -> Resolved
```

Additional status:

```text
Rejected
```

Recommended future lifecycle:

```text
Submitted -> Under Review -> Assigned -> In Progress -> Resolved -> Closed
```

## Priority Logic

Each complaint gets a priority score.

| Severity | Base Score |
| --- | --- |
| High | 3 |
| Medium | 2 |
| Low | 1 |

Formula:

```text
priority = severity base score + days since complaint submission
```

Higher-priority complaints appear first in the dashboard.

## Tech Stack

| Layer | Technology |
| --- | --- |
| Backend | Python, Flask |
| Database | SQLite |
| Authentication | Flask sessions, Werkzeug password hashing |
| Email | Flask-Mail with Gmail SMTP |
| Frontend | HTML, Jinja2, Bootstrap 5, custom CSS |
| Server | Gunicorn |
| Deployment | Render |

## Project Structure

```text
.
|-- app.py
|-- Procfile
|-- README.md
|-- requirements.txt
|-- .env.example
|-- .gitignore
|-- static/
|   |-- css/
|   |   `-- styles.css
|   `-- uploads/
|       `-- .gitkeep
`-- templates/
    |-- admin_portal.html
    |-- base.html
    |-- category.html
    |-- complaint.html
    |-- complaint_detail.html
    |-- dashboard.html
    |-- error.html
    |-- home.html
    |-- login.html
    |-- register.html
    |-- role.html
    |-- setup_admin.html
    `-- users.html
```

## Database Schema

The app creates and upgrades the SQLite database automatically at startup.

### `users`

| Column | Type | Description |
| --- | --- | --- |
| `id` | INTEGER | Primary key |
| `name` | TEXT | User display name |
| `email` | TEXT | Unique login email |
| `password` | TEXT | Hashed password |
| `role` | TEXT | `citizen`, `student`, `city_admin`, `university_admin`, or `super_admin` |

### `complaints`

| Column | Type | Description |
| --- | --- | --- |
| `id` | INTEGER | Primary key |
| `complaint_id` | TEXT | Public complaint reference ID |
| `title` | TEXT | Complaint title |
| `description` | TEXT | Complaint details |
| `location` | TEXT | Issue location |
| `status` | TEXT | Complaint status |
| `severity` | TEXT | Low, Medium, or High |
| `created_at` | TEXT | Submission timestamp |
| `updated_at` | TEXT | Last update timestamp |
| `image` | TEXT | Uploaded image filename |
| `user_email` | TEXT | Reporter email |
| `priority` | INTEGER | Calculated priority score |
| `category` | TEXT | `city` or `university` |
| `admin_note` | TEXT | Admin note or resolution update |

## Local Setup

### 1. Create virtual environment

```bash
python -m venv .venv
```

### 2. Activate virtual environment

Windows:

```bash
.venv\Scripts\activate
```

macOS/Linux:

```bash
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the app

```bash
python app.py
```

Open:

```text
http://localhost:5000
```

If port `5000` is already busy:

```bash
set PORT=5001
python app.py
```

## Environment Variables

Create a `.env` file using `.env.example` as reference:

```text
SECRET_KEY=replace-with-a-long-random-secret
SUPER_ADMIN_NAME=Super Admin
SUPER_ADMIN_EMAIL=admin@example.com
SUPER_ADMIN_PASSWORD=change-this-password
MAIL_USERNAME=your-gmail@gmail.com
MAIL_PASSWORD=your-gmail-app-password
MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USE_TLS=true
MAX_UPLOAD_MB=5
```

Mail settings are optional for local testing. If mail values are missing, status updates still work and emails are skipped.

## Render Deployment

Use these Render settings:

| Setting | Value |
| --- | --- |
| Runtime | Python |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `gunicorn app:app` |
| Health Check Path | `/health` |

Recommended Render environment variables:

```text
SECRET_KEY=your-production-secret
SUPER_ADMIN_NAME=Super Admin
SUPER_ADMIN_EMAIL=your-admin-email@example.com
SUPER_ADMIN_PASSWORD=your-strong-password
MAIL_USERNAME=your-gmail@gmail.com
MAIL_PASSWORD=your-gmail-app-password
MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USE_TLS=true
MAX_UPLOAD_MB=5
```

Important Render notes:

- SQLite is acceptable for demo deployment.
- For production, PostgreSQL is recommended.
- Render filesystems may reset unless persistent storage is configured.
- Uploaded files in `static/uploads/` may not persist permanently.
- Do not push `.env`, `database.db`, or real uploaded user files.

## Route Documentation

| Route | Method | Purpose |
| --- | --- | --- |
| `/` | GET | Home page with all three portals |
| `/portal/citizen` | GET | Starts Citizen Portal flow |
| `/portal/student` | GET | Starts Student Portal flow |
| `/admin` | GET | Admin Portal landing page |
| `/setup-admin` | GET, POST | First super admin setup |
| `/register` | GET, POST | Citizen/student account creation |
| `/login` | GET, POST | Portal-aware login |
| `/logout` | GET | Clear session and return home |
| `/dashboard` | GET | Role-based dashboard |
| `/category` | GET | System selector for super admin/legacy roles |
| `/set_category/<cat>` | GET | Sets active complaint system |
| `/complaint` | GET, POST | Submit complaint |
| `/complaint/<id>` | GET | Complaint detail page |
| `/update_status` | POST | Admin complaint update |
| `/users` | GET | Super admin user management |
| `/update_user_role` | POST | Super admin role update |
| `/health` | GET | Render health check |

## Demo Script

Use this flow during presentation:

1. Open the home page.
2. Show Citizen Portal, Student Portal, and Admin Portal.
3. Register as a citizen and submit one city complaint.
4. Register as a student and submit one Audisankara University complaint.
5. Open Admin Portal.
6. Create first super admin if needed.
7. Assign one account as City Admin and one as University Admin.
8. Login as City Admin and show only city complaints.
9. Login as University Admin and show only university complaints.
10. Update a complaint status and admin note.
11. Login as the reporter and show the updated status.

## Known Limitations

- SQLite is used for simplicity and demo deployment.
- Uploaded files may not persist permanently on Render without persistent storage.
- CSRF protection is not added yet.
- Department assignment is not implemented yet.
- Complaint status history is not stored in a separate table yet.
- Email depends on valid Gmail SMTP credentials.

## Future Enhancements

- Department assignment for city and university teams.
- Complaint status history table.
- Resolution proof upload by admins.
- User feedback or rating after resolution.
- Dashboard analytics and charts.
- CSV/PDF report export.
- CSRF protection with Flask-WTF.
- PostgreSQL support for production deployment.
- Automated tests for auth, complaint submission, dashboards, and role management.

