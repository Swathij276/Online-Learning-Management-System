# 📚 Syllabus Tracker — Academic Management & Progress Tracking Platform

[![Django](https://img.shields.io/badge/Django-6.0-092E20?style=for-the-badge&logo=django&logoColor=white)](https://www.djangoproject.com/)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![SQLite](https://img.shields.io/badge/Database-SQLite3-003B57?style=for-the-badge&logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](https://opensource.org/licenses/MIT)

A full-stack, enterprise-grade academic platform built with **Django** designed to monitor curriculum coverage, streamline student-teacher communications, record daily lecture progress with study material attachments, handle student grievances, and generate institutional PDF/CSV analytics reports.

---

## 🌟 Key Capabilities & Features

### 👨‍🏫 Teacher Portal
- **Real-Time Syllabus Dashboard**: Track subject-wise coverage percentage, upcoming topics, and behind-schedule alerts.
- **One-Click Topic Status Toggle**: Mark individual syllabus topics as completed or pending directly from the dashboard.
- **Daily Lecture Logs**: Record hours conducted, summary notes, and attach lecture documents (PDF, DOCX, PPT, etc. up to 10MB).
- **Interactive Student Messaging**: Real-time communication directory with live AJAX polling.
- **Academic Export Engine**: Generate customized PDF reports and CSV datasets for syllabus progress.

### 👨‍🎓 Student Portal
- **Subject Coverage Visualizer**: View exact percentage progress for all enrolled subjects.
- **Upcoming Lecture Schedule**: Track topics planned for the upcoming week.
- **Lecture Notes & Materials**: Access notes and download attachments uploaded by instructors.
- **Direct Faculty Messaging**: Send inquiries to teachers and institutional administrators.
- **Grievance & Complaint Portal**: Submit formal complaints with real-time status tracking (*Pending* / *Resolved*).

### 👑 Principal Admin Portal
- **Institutional Overview**: High-level metrics on total faculty, student body, active courses, and grievance resolution rates.
- **User Directory Management**: Add, view, edit roles, and delete teachers or students with credential validation.
- **Curriculum Health Oversight**: Monitor which subjects are on track or behind schedule (< 50% coverage).
- **Grievance Resolution**: Review student complaints and toggle resolution status.

---

## 🏗 Architecture & Data Flow

```mermaid
graph TD
    User([User: Student / Teacher / Principal]) --> Auth[Authentication & Role Decorator Guard]
    Auth -->|Teacher| TD[Teacher Dashboard]
    Auth -->|Student| SD[Student Dashboard]
    Auth -->|Principal| PD[Principal Admin Dashboard]
    
    TD --> Log[Daily Lecture Log & Attachment Upload]
    TD --> Toggle[Topic Status Toggle]
    TD --> Chat[Real-Time Chat Engine]
    
    SD --> ProgressView[Syllabus Progress Breakdown]
    SD --> Notes[Download Lecture Materials]
    SD --> Complaint[Submit Grievance]
    SD --> Chat
    
    PD --> ManageUsers[Faculty & Student Directory]
    PD --> Oversight[Subject Progress Monitoring]
    PD --> ResolveComplaint[Resolve Grievances]
    
    TD --> ReportEngine[PDF & CSV Report Generator]
    SD --> ReportEngine
    PD --> ReportEngine
```

---

## 🛠 Technology Stack

- **Backend Framework**: Django 6.0 (Python 3.11+)
- **Database**: SQLite3 (Production configurable for PostgreSQL)
- **Frontend / Styling**: Vanilla CSS (Custom Design System, Glassmorphism, Responsive Grid)
- **Charts & Visualization**: Chart.js (Interactive Doughnut Analytics)
- **PDF Generation**: ReportLab 4.x
- **Icons & Typography**: Font Awesome 6.5, Google Fonts (Poppins)
- **WSGI / Server**: Gunicorn

---

## 📂 Project Structure

```plaintext
syllabus_tracker/
│
├── accounts/                  # Authentication, CustomUser model & role-based guards
│   ├── decorators.py          # @teacher_required, @student_required, @principal_required
│   ├── models.py              # CustomUser model (role synchronization & metadata)
│   ├── tests.py               # Authentication & authorization test cases
│   ├── urls.py                # Login, user management, and dashboard routes
│   └── views.py               # User creation, authentication, role dashboards
│
├── courses/                   # Core curriculum, units, topics & enrollment
│   ├── models.py              # Course, Unit, Topic, Enrollment models & progress metrics
│   ├── tests.py               # Syllabus calculation and dashboard test suite
│   ├── urls.py                # Course dashboard and status toggle routes
│   └── views.py               # Dashboards, topic toggle endpoint
│
├── progress/                  # Daily logs, chat messaging & grievance handling
│   ├── models.py              # DailyProgress, ChatMessage, Complaint models
│   ├── tests.py               # Daily logging, AJAX chat, and complaint test cases
│   ├── urls.py                # Progress, chat room, and complaint URLs
│   └── views.py               # File validation, AJAX message polling, grievances
│
├── report/                    # PDF and CSV reporting engine
│   ├── tests.py               # ReportLab PDF and CSV export unit tests
│   ├── urls.py                # Report download endpoints
│   └── views.py               # PDF Canvas drawing and CSV data streaming
│
├── syllabus_tracker/          # Project configuration root
│   ├── settings.py            # Environment-driven Django settings & security configuration
│   ├── urls.py                # Root URL router
│   └── wsgi.py                # WSGI entry point
│
├── templates/                 # Glassmorphic HTML templates
│   ├── add_progress.html      # Lecture logging form with file attachments
│   ├── admin_login.html       # Principal login page
│   ├── chat_room.html         # Live AJAX chat interface
│   ├── chat_select.html       # Message contact directory
│   ├── home.html              # Landing page
│   ├── principal_dashboard.html # Institutional administration control panel
│   ├── student_dashboard.html # Student progress dashboard & lecture log feed
│   ├── submit_complaint.html  # Student grievance submission portal
│   ├── teacher_dashboard.html # Faculty dashboard with topic checklists
│   └── report/                # Teacher and Student report views
│
├── static/                    # CSS stylesheets and UI assets
├── media/                     # Uploaded lecture materials and documents
├── requirements.txt           # Python dependency specifications
├── .env.example               # Environment variables template
├── .gitignore                 # Version control exclusions
└── manage.py                  # Django CLI management script
```

---

## ⚙️ Installation & Setup

### 1. Prerequisites
- Python 3.10 or higher
- Git

### 2. Clone the Repository
```bash
git clone https://github.com/vibeshmourya/academic-syllabus-tracker.git
cd syllabus-tracker
```

### 3. Set Up Virtual Environment
```bash
# Windows
python -m venv venv
venv\Scripts\activate

# macOS / Linux
python3 -m venv venv
source venv/bin/activate
```

### 4. Install Dependencies
```bash
pip install -r requirements.txt
```

### 5. Configure Environment Variables
Copy `.env.example` to `.env` and adjust values as needed:
```bash
# Windows (PowerShell)
Copy-Item .env.example .env

# macOS / Linux
cp .env.example .env
```

### 6. Apply Database Migrations
```bash
python manage.py migrate
```

### 7. Create a Superuser / Principal Admin
```bash
python manage.py createsuperuser
```

### 8. Run the Development Server
```bash
python manage.py runserver
```
Visit `http://127.0.0.1:8000/` in your browser.

---

## 🧪 Automated Testing Suite

The project includes an automated test suite covering all critical workflows:
- User role synchronization & security access control
- Syllabus progress percentage calculation
- Topic completion toggle
- Secure lecture logging & file uploads
- Real-time chat message delivery & AJAX polling
- PDF and CSV report generation

To execute the test suite:
```bash
python manage.py test
```

---

## 📱 Flutter Android Mobile App (`mobile/`)

The repository includes a native **Flutter** Android application in the `mobile/` directory powered by the `/api/v1/` REST API (see [API_DOCUMENTATION.md](API_DOCUMENTATION.md)).

### 1. Prerequisites
- Flutter SDK (3.x+) & Dart
- Android Studio with Android SDK & Emulator (or a physical Android device with USB debugging)

### 2. Run the Django Backend for Mobile
When testing on an Android emulator or physical device, bind Django to `0.0.0.0:8000` so devices can reach it:
```bash
python manage.py runserver 0.0.0.0:8000
```

### 3. Open & Run in Android Studio
1. Open the `mobile/` folder in **Android Studio** (or run from terminal).
2. Fetch dependencies:
   ```bash
   cd mobile
   flutter pub get
   ```
3. Run on an Android Emulator or connected device:
   ```bash
   flutter run
   ```

### 4. Backend URL Configuration (Emulator vs Physical Device vs Production)
You can switch environments directly inside the app (**Server** button on the Login screen or **Profile → Server Connection**) or at build time via `--dart-define`:
- **Android Emulator**: `http://10.0.2.2:8000` (default)
- **Physical Android Device**: `http://<YOUR_PC_LAN_IP>:8000` (ensure phone and PC are on the same Wi-Fi network and port `8000` is allowed through the firewall)
- **Production**: `https://syllabus-tracker-l115.onrender.com`

### 5. Build Release APK
From `mobile/`:
```bash
flutter build apk --release
```
Or with a custom production backend URL:
```bash
flutter build apk --release --dart-define=API_BASE_URL=https://your-backend.example.com
```
The generated APK is saved to:
```text
mobile/build/app/outputs/flutter-apk/app-release.apk
```
In Android Studio, you can also use **Build → Flutter → Build APK**.

---

## 🔒 Security Highlights

- **Externalized Secrets**: Secret key and debug flags managed through environment variables.
- **Strict Role-Based Access Control**: Prevents privilege escalation and IDOR attacks on user management endpoints.
- **File Upload Safeguards**: Whitelist validation of extensions (`.pdf`, `.docx`, `.png`, etc.) and a 10MB file size ceiling.
- **Cross-Site Request Forgery (CSRF)**: All forms enforce Django's CSRF token protection.
- **Robust Exception Handling**: Graceful 404 handling and error messages replacing unhandled model lookups.

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).
