# Academic Syllabus Tracker — REST API v1 Documentation

Base URL: `<HOST>/api/v1`

- **Android Emulator**: `http://10.0.2.2:8000/api/v1`
- **Physical Android Device**: `http://<YOUR_PC_LAN_IP>:8000/api/v1`
- **Production**: `https://syllabus-tracker-l115.onrender.com/api/v1`

All authenticated endpoints require:

```http
Authorization: Bearer <access_token>
```

---

## 1. Authentication & Profile

| Endpoint | Method | Auth | Roles | Description |
| --- | --- | --- | --- | --- |
| `/auth/login/` | `POST` | Public | All | Authenticate with username or email & password; returns JWT access/refresh tokens and user object. |
| `/auth/refresh/` | `POST` | Public | All | Exchange `refresh_token` for a new `access_token` and `refresh_token`. |
| `/auth/logout/` | `POST` | Bearer | All | Confirm logout on server (client clears stored tokens). |
| `/auth/profile/` | `GET`, `PATCH` | Bearer | All | Get or update `first_name`, `last_name`, `email` for current user. |
| `/auth/change-password/` | `POST` | Bearer | All | Verify `current_password` and set `new_password` using Django password validators. |

### `POST /auth/login/`
**Request:**
```json
{
  "username": "student1",
  "password": "Password@123"
}
```
**Response (`200 OK`):**
```json
{
  "success": true,
  "message": "Welcome back, student1!",
  "data": {
    "access_token": "<jwt>",
    "refresh_token": "<jwt>",
    "user": {
      "id": 3,
      "username": "student1",
      "email": "student@edu.test",
      "first_name": "",
      "last_name": "",
      "display_name": "student1",
      "role": "Student",
      "user_type": "student"
    }
  }
}
```

---

## 2. Dashboards

| Endpoint | Method | Auth | Roles | Description |
| --- | --- | --- | --- | --- |
| `/student/dashboard/` | `GET` | Bearer | Student, Superuser | Overall progress, enrolled courses, upcoming topics (7 days), missed topics, recently completed topics, and recent lecture logs. |
| `/teacher/dashboard/` | `GET` | Bearer | Teacher, Principal, Superuser | Overall progress, assigned courses, behind-schedule count, upcoming/missed topics, and recent lecture logs. |
| `/principal/dashboard/` | `GET` | Bearer | Principal, Admin, Superuser | Institutional metrics (total students, teachers, subjects, completion %, behind schedule, complaints), courses, users, and recent complaints. |

---

## 3. Courses, Units & Topics

| Endpoint | Method | Auth | Roles | Description |
| --- | --- | --- | --- | --- |
| `/courses/` | `GET` | Bearer | All | List accessible courses (`?include_units=true` includes nested units and topics). |
| `/courses/<course_id>/` | `GET` | Bearer | All (scoped) | Detailed course info, units, topics, and recent lecture logs. |
| `/topics/<topic_id>/toggle/` | `POST` | Bearer | Teacher (owner), Principal, Superuser | Toggle `is_completed` on a topic and return updated unit & course completion percentages. |

---

## 4. Daily Lecture Logs & Materials

| Endpoint | Method | Auth | Roles | Description |
| --- | --- | --- | --- | --- |
| `/lecture-logs/` | `GET` | Bearer | All (scoped) | List daily lecture logs (`?course_id=<id>` optional). |
| `/lecture-logs/` | `POST` | Bearer | Teacher, Principal, Superuser | Create a lecture log (`multipart/form-data` or JSON). Supports `topic_id`, `date` (`YYYY-MM-DD`), `lectures_covered`, `notes`, `mark_completed`, and `attachment` (max 10 MB; `.pdf`, `.doc`, `.docx`, `.txt`, `.png`, `.jpg`, `.jpeg`, `.ppt`, `.pptx`, `.zip`). |
| `/materials/` | `GET` | Bearer | All (scoped) | List all lecture logs that have attached study materials (`?course_id=<id>` optional). |

---

## 5. Messaging

| Endpoint | Method | Auth | Roles | Description |
| --- | --- | --- | --- | --- |
| `/chat/contacts/` | `GET` | Bearer | All | Role-filtered contact directory with last message preview. |
| `/chat/<user_id>/` | `GET`, `POST` | Bearer | All | Fetch message history with `<user_id>` or send a new message (`{"message": "..."}`). |

---

## 6. Complaints & Grievances

| Endpoint | Method | Auth | Roles | Description |
| --- | --- | --- | --- | --- |
| `/complaints/` | `GET` | Bearer | Student (own), Principal (all) | List complaints (`?status=Pending\|Resolved`). |
| `/complaints/` | `POST` | Bearer | Student, Superuser | Submit a complaint (`{"title": "...", "message": "..."}`). |
| `/complaints/<id>/resolve/` | `POST` | Bearer | Principal, Admin, Superuser | Mark a complaint as `Resolved`. |
| `/complaints/<id>/` | `DELETE` | Bearer | Principal, Admin, Superuser | Delete a complaint. |

---

## 7. Principal User Management

| Endpoint | Method | Auth | Roles | Description |
| --- | --- | --- | --- | --- |
| `/principal/users/` | `GET`, `POST` | Bearer | Principal, Admin, Superuser | List users (`?role=Teacher\|Student\|Principal`) or create a new user (`username`, `password`, `role`, optional `email`, `first_name`, `last_name`). |
| `/principal/users/<id>/` | `GET`, `PATCH`, `DELETE` | Bearer | Principal, Admin, Superuser | View, update (`username`, `role`, `email`, `first_name`, `last_name`), or delete a user. |

---

## 8. Reports

| Endpoint | Method | Auth | Roles | Description |
| --- | --- | --- | --- | --- |
| `/reports/summary/` | `GET` | Bearer | All (scoped) | JSON summary of overall completion, completed/pending topics, and per-course breakdown. |
| `/reports/download/pdf/` | `GET` | Bearer | All (scoped) | Download role-scoped ReportLab PDF report. |
| `/reports/download/csv/` | `GET` | Bearer | All (scoped) | Download role-scoped CSV report. |

