# Mentor_Mentee
# 🎓 Mentor Mentee Management System

A web-based **Mentor Mentee Management System** designed to simplify communication, student monitoring, attendance management, task tracking, and academic administration within a college.

The system provides role-based dashboards for Admin, HOD, Mentors, Staff, and Students, making academic management more organized and efficient.

## 🚀 Project Overview

The Mentor Mentee Management System helps colleges manage student-mentor interactions through a centralized web application.

It provides different dashboards and navigation options according to user roles, allowing users to access relevant information and perform their assigned activities.

## ✨ Key Features

### 👨‍💼 Admin Module
- Admin Dashboard
- User Management
- Student Management
- Mentor Management
- Staff Management
- Device Management
- System Settings
- Audit Logs

### 🎓 HOD Module
- HOD Dashboard
- Student Management
- Staff Management
- Attendance Monitoring
- Task Management
- Analytics
- Reports

### 👨‍🏫 Mentor Module
- Mentor Dashboard
- My Students
- Attendance Management
- Instructions
- Broadcast Messages
- Task Management
- Notifications
- Reports

### 👨‍💻 Staff Module
- Staff Dashboard
- Attendance
- My Tasks
- Notifications

### 👨‍🎓 Student Module
- Student Dashboard
- Overall Attendance Summary
- Subject-wise Attendance
- Pending Tasks
- Recent Notifications
- Student Profile

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| Python | Backend programming |
| Flask | Web application framework and API |
| MySQL | Database management |
| HTML5 | Webpage structure |
| CSS3 | Styling and responsive design |
| JavaScript | Frontend functionality |
| Bootstrap | Responsive UI components |
| Chart.js | Dashboard charts |
| Font Awesome | Icons |
| Git & GitHub | Version control |

## 📁 Project Structure

```text
mentor_mentee_UI/
│
├── app.py
├── requirements.txt
│
├── frontend/
│   ├── static/
│   │   ├── css/
│   │   │   └── app.css
│   │   │
│   │   ├── js/
│   │   │   ├── components/
│   │   │   │   ├── charts.js
│   │   │   │   ├── dataTable.js
│   │   │   │   ├── navigation.js
│   │   │   │   └── theme.js
│   │   │   │
│   │   │   ├── core/
│   │   │   │   ├── api.js
│   │   │   │   ├── endpoints.js
│   │   │   │   └── ui.js
│   │   │   │
│   │   │   └── pages/
│   │   │       ├── login.js
│   │   │       ├── mentor-students.js
│   │   │       └── student-dashboard.js
│   │   │
│   │   ├── web_favicon.png
│   │   └── 2.ico
│   │
│   └── templates/
│       ├── base.html
│       ├── login.html
│       ├── placeholder.html
│       ├── mentor/
│       │   └── students.html
│       └── student/
│           └── dashboard.html
│
└── README.md
```

## ⚙️ Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/Kunal13231/mentor_mentee_UI.git
```

### 2. Open the Project Folder

```bash
cd mentor_mentee_UI
```

### 3. Create a Virtual Environment

```bash
python -m venv .venv
```

### 4. Activate Virtual Environment

For Windows PowerShell:

```powershell
.venv\Scripts\Activate
```

### 5. Install Dependencies

```bash
pip install -r requirements.txt
```

### 6. Configure a dedicated MySQL development database

Use MySQL 8.4 LTS and create a **new, dedicated development schema** with `utf8mb4`; do not point this setup at a production or existing database. In Workbench, first check that `mentor_mentee_dev` does not already exist, then create it with:

```sql
CREATE DATABASE mentor_mentee_dev
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;
```

Create a least-privilege application user in Workbench's **Users and Privileges** and grant access only to `mentor_mentee_dev`. Keep its generated password local and put it only in `.env`.

Copy the example configuration and fill it in locally:

```powershell
Copy-Item .env.example .env
notepad .env
```

The `.env` file is Git-ignored. Never paste database passwords into chat, commit them, or use the MySQL root account for the app. For the exact schema and table relationships, see [DATABASE_ARCHITECTURE.md](./DATABASE_ARCHITECTURE.md).

Set `SESSION_SECRET` in `.env` to a locally generated random value before using database-backed accounts:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Paste the generated output directly into the local `.env`; do not share or commit it.

Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, and `SMTP_FROM`
in `.env` to enable student registration email. Port `587` uses STARTTLS; port
`465` uses SSL. Use an SMTP app password where your mail provider requires one.
Students can create an account from the **Create an account** link on the login
page; they must enter the emailed six-digit code within 10 minutes before they
can sign in. Codes expire after 10 minutes, allow five attempts, and can be
resent once per minute from the verification page.
After updating an existing installation, run `python -m flask --app app db upgrade`
to create the OTP storage table before starting the app.

### 7. Apply migrations and demo data

```powershell
python -m flask --app app db upgrade
```

Optionally run [seed.sql](./seed.sql) once against the newly migrated development schema in MySQL Workbench. It contains hashed password values only. Database accounts authenticate against the configured database; the existing demo credentials remain available as a fallback for the mock API preview when no matching database account exists.

To use Admin account management, sign in with a database-backed Admin account. If its password is not known (for example, a seeded demo account), set it through the hidden terminal prompt:

```powershell
python -m flask --app app set-user-password --email "existing.admin@college.edu"
```

The password is entered and confirmed locally, never as a command argument. Admins can create Student, Mentor, Staff, HOD, and Admin accounts from **Admin → Users**. The account creator chooses an initial password; the database stores only its one-way hash. Every role has a **Security** page to change their own password after confirming the current password. A successful password change invalidates the current session and requires signing in again.

Check database connectivity and its configured charset/engine with:

```powershell
python database_check.py
```

### 8. Run the Application

```bash
python app.py
```

Open your browser and visit:

```text
http://127.0.0.1:5000
```

Run the focused schema and frontend regression tests with:

```powershell
python -m unittest discover -s tests -v
```

## 🔐 User Roles

The system supports the following user roles:

- Admin
- HOD
- Mentor
- Staff
- Student

Each role has its own dashboard and role-based navigation.

## 🎯 Project Objectives

- To simplify student and mentor management.
- To provide centralized academic information.
- To improve communication between mentors and students.
- To monitor student attendance.
- To manage academic tasks and notifications.
- To provide role-based access to different users.
- To make college administration more efficient.

## 🔮 Future Scope

- Fingerprint-based attendance integration using ESP32.
- Automated attendance recording.
- Email and SMS notifications.
- Advanced student performance analytics.
- Downloadable attendance and academic reports.
- Mobile-friendly application enhancements.

## 👨‍💻 Developed By

**Kunal Vitthal Shinde**

GitHub: https://github.com/Kunal13231

Project Repository: https://github.com/Kunal13231/mentor_mentee_UI

---

⭐ If you find this project useful, consider giving the repository a star!