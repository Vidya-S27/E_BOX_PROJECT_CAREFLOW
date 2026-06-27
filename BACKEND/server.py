from datetime import date, datetime, timedelta
import hashlib
import json
import secrets
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "careflow.sqlite3"
ALLOWED_STATUSES = {"serving", "completed", "absent"}


def hash_password(password):
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def row_to_dict(row):
    return {key: row[key] for key in row.keys()}


def init_db():
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email VARCHAR(255) UNIQUE NOT NULL,
                password_hash VARCHAR(255) NOT NULL,
                full_name VARCHAR(255) NOT NULL,
                role TEXT CHECK(role IN ('patient', 'doctor')) NOT NULL,
                session_token VARCHAR(255)
            );

            CREATE TABLE IF NOT EXISTS doctors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                specialty VARCHAR(255) NOT NULL,
                room_number VARCHAR(64) NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                doctor_id INTEGER NOT NULL,
                appointment_date DATE NOT NULL,
                time_slot VARCHAR(64) NOT NULL,
                queue_number INTEGER NOT NULL,
                status TEXT CHECK(status IN ('scheduled', 'serving', 'completed', 'absent')) NOT NULL,
                FOREIGN KEY (patient_id) REFERENCES users(id),
                FOREIGN KEY (doctor_id) REFERENCES doctors(id)
            );
            """
        )
        user_count = conn.execute("SELECT COUNT(*) AS count FROM users").fetchone()["count"]
        if user_count:
            return

        seed_users = [
            ("patient@careflow.test", "patient123", "Maya Srinivasan", "patient"),
            ("doctor@careflow.test", "doctor123", "Dr. Arjun Mehta", "doctor"),
            ("cardio@careflow.test", "doctor123", "Dr. Priya Nair", "doctor"),
            ("patient2@careflow.test", "patient123", "Rohan Das", "patient"),
        ]
        for email, password, full_name, role in seed_users:
            conn.execute(
                """
                INSERT INTO users (email, password_hash, full_name, role)
                VALUES (?, ?, ?, ?)
                """,
                (email, hash_password(password), full_name, role),
            )

        doctor_rows = conn.execute(
            "SELECT id, email FROM users WHERE role = 'doctor' ORDER BY id"
        ).fetchall()
        specialties = {
            "doctor@careflow.test": ("General Medicine", "A-104"),
            "cardio@careflow.test": ("Cardiology", "B-212"),
        }
        for doctor in doctor_rows:
            specialty, room = specialties[doctor["email"]]
            conn.execute(
                "INSERT INTO doctors (user_id, specialty, room_number) VALUES (?, ?, ?)",
                (doctor["id"], specialty, room),
            )

        today = date.today().isoformat()
        patient_id = conn.execute(
            "SELECT id FROM users WHERE email = 'patient2@careflow.test'"
        ).fetchone()["id"]
        doctor_id = conn.execute("SELECT id FROM doctors ORDER BY id LIMIT 1").fetchone()["id"]
        conn.execute(
            """
            INSERT INTO appointments
                (patient_id, doctor_id, appointment_date, time_slot, queue_number, status)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (patient_id, doctor_id, today, "09:00-09:30", 1, "scheduled"),
        )


class CareFlowHandler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_common_headers()
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in {"/", "/api", "/api/v1"}:
            return self.api_index()
        if parsed.path == "/api/v1/doctors":
            return self.get_doctors()
        if parsed.path == "/api/v1/appointments/doctor/today":
            return self.get_doctor_today()
        if parsed.path == "/api/v1/appointments/patient":
            return self.get_patient_appointments()
        if parsed.path == "/api/v1/metrics/throughput/week":
            return self.get_weekly_throughput()
        self.not_found()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/v1/auth/login":
            return self.login()
        if parsed.path == "/api/v1/auth/register":
            return self.register()
        if parsed.path == "/api/v1/appointments/book":
            return self.book_appointment()
        self.not_found()

    def do_PATCH(self):
        parsed = urlparse(self.path)
        parts = parsed.path.strip("/").split("/")
        if len(parts) == 5 and parts[:3] == ["api", "v1", "appointments"] and parts[4] == "status":
            try:
                appointment_id = int(parts[3])
            except ValueError:
                return self.error(400, "Appointment id must be an integer.")
            return self.update_status(appointment_id)
        self.not_found()

    def send_common_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Content-Type", "application/json")

    def json_response(self, status, payload):
        body = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(status)
        self.send_common_headers()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def error(self, status, message):
        return self.json_response(status, {"error": message})

    def not_found(self):
        return self.error(404, "Route not found. Open /api/v1 to see available CareFlow routes.")

    def api_index(self):
        return self.json_response(
            200,
            {
                "service": "CareFlow API",
                "frontend": "http://127.0.0.1:5173",
                "routes": {
                    "public": ["GET /api/v1/doctors"],
                    "auth": ["POST /api/v1/auth/login", "POST /api/v1/auth/register"],
                    "patient": [
                        "GET /api/v1/appointments/patient",
                        "POST /api/v1/appointments/book",
                    ],
                    "doctor": [
                        "GET /api/v1/appointments/doctor/today",
                        "PATCH /api/v1/appointments/<id>/status",
                        "GET /api/v1/metrics/throughput/week",
                    ],
                },
                "demo_logins": {
                    "patient": "patient@careflow.test / patient123",
                    "doctor": "doctor@careflow.test / doctor123",
                },
            },
        )

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError:
            raise ValueError("Request body must be valid JSON.")

    def auth_user(self, expected_role=None):
        token = self.headers.get("Authorization", "").strip()
        if token.lower().startswith("bearer "):
            token = token[7:].strip()
        if not token:
            return None
        with get_db() as conn:
            user = conn.execute(
                "SELECT * FROM users WHERE session_token = ?",
                (token,),
            ).fetchone()
        if not user or (expected_role and user["role"] != expected_role):
            return None
        return row_to_dict(user)

    def login(self):
        try:
            payload = self.read_json()
        except ValueError as exc:
            return self.error(400, str(exc))
        email = payload.get("email", "").strip().lower()
        password = payload.get("password", "")
        with get_db() as conn:
            user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if not user or user["password_hash"] != hash_password(password):
                return self.error(401, "Invalid email or password.")
            token = secrets.token_urlsafe(32)
            conn.execute("UPDATE users SET session_token = ? WHERE id = ?", (token, user["id"]))
        return self.json_response(
            200,
            {
                "token": token,
                "user": {
                    "id": user["id"],
                    "email": user["email"],
                    "full_name": user["full_name"],
                    "role": user["role"],
                },
            },
        )

    def register(self):
        try:
            payload = self.read_json()
        except ValueError as exc:
            return self.error(400, str(exc))

        email = payload.get("email", "").strip().lower()
        password = payload.get("password", "")
        full_name = payload.get("full_name", "").strip()
        role = payload.get("role", "").strip().lower()
        specialty = payload.get("specialty", "").strip()
        room_number = payload.get("room_number", "").strip()

        if not email or "@" not in email:
            return self.error(400, "A valid email is required.")
        if len(password) < 6:
            return self.error(400, "Password must be at least 6 characters.")
        if not full_name:
            return self.error(400, "Full name is required.")
        if role not in {"patient", "doctor"}:
            return self.error(400, "Role must be patient or doctor.")
        if role == "doctor" and (not specialty or not room_number):
            return self.error(400, "Doctor registration requires specialty and room number.")

        with get_db() as conn:
            existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
            if existing:
                return self.error(409, "An account already exists for this email.")

            token = secrets.token_urlsafe(32)
            cursor = conn.execute(
                """
                INSERT INTO users (email, password_hash, full_name, role, session_token)
                VALUES (?, ?, ?, ?, ?)
                """,
                (email, hash_password(password), full_name, role, token),
            )
            user_id = cursor.lastrowid
            if role == "doctor":
                conn.execute(
                    "INSERT INTO doctors (user_id, specialty, room_number) VALUES (?, ?, ?)",
                    (user_id, specialty, room_number),
                )

        return self.json_response(
            201,
            {
                "token": token,
                "user": {
                    "id": user_id,
                    "email": email,
                    "full_name": full_name,
                    "role": role,
                },
            },
        )

    def get_doctors(self):
        with get_db() as conn:
            rows = conn.execute(
                """
                SELECT doctors.id, users.full_name AS name, doctors.specialty, doctors.room_number
                FROM doctors
                JOIN users ON users.id = doctors.user_id
                ORDER BY users.full_name
                """
            ).fetchall()
        return self.json_response(200, {"doctors": [row_to_dict(row) for row in rows]})

    def book_appointment(self):
        user = self.auth_user("patient")
        if not user:
            return self.error(401, "A valid patient token is required.")
        try:
            payload = self.read_json()
        except ValueError as exc:
            return self.error(400, str(exc))

        doctor_id = payload.get("doctor_id")
        appointment_date = payload.get("appointment_date")
        time_slot = payload.get("time_slot", "").strip()
        if not isinstance(doctor_id, int) or not appointment_date or not time_slot:
            return self.error(400, "doctor_id, appointment_date, and time_slot are required.")
        try:
            datetime.strptime(appointment_date, "%Y-%m-%d")
        except ValueError:
            return self.error(400, "appointment_date must use YYYY-MM-DD.")

        with get_db() as conn:
            doctor = conn.execute("SELECT id FROM doctors WHERE id = ?", (doctor_id,)).fetchone()
            if not doctor:
                return self.error(404, "Doctor not found.")
            current_max = conn.execute(
                """
                SELECT COALESCE(MAX(queue_number), 0) AS current_max
                FROM appointments
                WHERE doctor_id = ? AND appointment_date = ?
                """,
                (doctor_id, appointment_date),
            ).fetchone()["current_max"]
            queue_number = current_max + 1
            cursor = conn.execute(
                """
                INSERT INTO appointments
                    (patient_id, doctor_id, appointment_date, time_slot, queue_number, status)
                VALUES (?, ?, ?, ?, ?, 'scheduled')
                """,
                (user["id"], doctor_id, appointment_date, time_slot, queue_number),
            )
            appointment_id = cursor.lastrowid

        return self.json_response(
            201,
            {
                "appointment": {
                    "id": appointment_id,
                    "patient_id": user["id"],
                    "doctor_id": doctor_id,
                    "appointment_date": appointment_date,
                    "time_slot": time_slot,
                    "queue_number": queue_number,
                    "status": "scheduled",
                }
            },
        )

    def get_doctor_id_for_user(self, user_id):
        with get_db() as conn:
            doctor = conn.execute("SELECT id FROM doctors WHERE user_id = ?", (user_id,)).fetchone()
        return doctor["id"] if doctor else None

    def get_doctor_today(self):
        user = self.auth_user("doctor")
        if not user:
            return self.error(401, "A valid doctor token is required.")
        doctor_id = self.get_doctor_id_for_user(user["id"])
        if not doctor_id:
            return self.error(403, "Doctor profile not found.")

        with get_db() as conn:
            rows = conn.execute(
                """
                SELECT
                    appointments.id,
                    appointments.appointment_date,
                    appointments.time_slot,
                    appointments.queue_number,
                    appointments.status,
                    users.full_name AS patient_name
                FROM appointments
                JOIN users ON users.id = appointments.patient_id
                WHERE appointments.doctor_id = ? AND appointments.appointment_date = ?
                ORDER BY appointments.queue_number ASC
                """,
                (doctor_id, date.today().isoformat()),
            ).fetchall()
        return self.json_response(200, {"appointments": [row_to_dict(row) for row in rows]})

    def get_patient_appointments(self):
        user = self.auth_user("patient")
        if not user:
            return self.error(401, "A valid patient token is required.")
        today = date.today().isoformat()
        with get_db() as conn:
            rows = conn.execute(
                """
                SELECT
                    appointments.id,
                    appointments.appointment_date,
                    appointments.time_slot,
                    appointments.queue_number,
                    appointments.status,
                    doctors.room_number,
                    doctors.specialty,
                    doctor_users.full_name AS doctor_name
                FROM appointments
                JOIN doctors ON doctors.id = appointments.doctor_id
                JOIN users AS doctor_users ON doctor_users.id = doctors.user_id
                WHERE appointments.patient_id = ? AND appointments.appointment_date >= ?
                ORDER BY appointments.appointment_date, appointments.queue_number
                """,
                (user["id"], today),
            ).fetchall()
        return self.json_response(200, {"appointments": [row_to_dict(row) for row in rows]})

    def update_status(self, appointment_id):
        user = self.auth_user("doctor")
        if not user:
            return self.error(401, "A valid doctor token is required.")
        try:
            payload = self.read_json()
        except ValueError as exc:
            return self.error(400, str(exc))
        status = payload.get("status")
        if status not in ALLOWED_STATUSES:
            return self.error(400, "status must be serving, completed, or absent.")
        doctor_id = self.get_doctor_id_for_user(user["id"])
        if not doctor_id:
            return self.error(403, "Doctor profile not found.")

        with get_db() as conn:
            appointment = conn.execute(
                "SELECT id FROM appointments WHERE id = ? AND doctor_id = ?",
                (appointment_id, doctor_id),
            ).fetchone()
            if not appointment:
                return self.error(404, "Appointment not found for this doctor.")
            conn.execute(
                "UPDATE appointments SET status = ? WHERE id = ?",
                (status, appointment_id),
            )
        return self.json_response(200, {"appointment_id": appointment_id, "status": status})

    def get_weekly_throughput(self):
        user = self.auth_user("doctor")
        if not user:
            return self.error(401, "A valid doctor token is required.")
        doctor_id = self.get_doctor_id_for_user(user["id"])
        if not doctor_id:
            return self.error(403, "Doctor profile not found.")

        today = date.today()
        week_start = today - timedelta(days=6)
        with get_db() as conn:
            rows = conn.execute(
                """
                SELECT appointment_date, COUNT(*) AS completed_count
                FROM appointments
                WHERE doctor_id = ?
                    AND status = 'completed'
                    AND appointment_date BETWEEN ? AND ?
                GROUP BY appointment_date
                """,
                (doctor_id, week_start.isoformat(), today.isoformat()),
            ).fetchall()
        counts = {row["appointment_date"]: row["completed_count"] for row in rows}
        data = []
        for offset in range(7):
            current = week_start + timedelta(days=offset)
            data.append(
                {
                    "day": current.strftime("%a"),
                    "date": current.isoformat(),
                    "completed": counts.get(current.isoformat(), 0),
                }
            )
        return self.json_response(200, {"throughput": data})

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    init_db()
    server = ThreadingHTTPServer(("127.0.0.1", 8000), CareFlowHandler)
    print("CareFlow API running at http://127.0.0.1:8000")
    server.serve_forever()
