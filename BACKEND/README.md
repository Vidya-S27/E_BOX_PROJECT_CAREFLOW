# CareFlow Backend

Small standard-library Python API with SQLite persistence.

## Run

```powershell
python server.py
```

The API listens on `http://127.0.0.1:8000` and creates `careflow.sqlite3` on first run.

## Seed Logins

- Patient: `patient@careflow.test` / `patient123`
- Doctor: `doctor@careflow.test` / `doctor123`
- Doctor: `cardio@careflow.test` / `doctor123`

## Core Routes

- `GET /api/v1/doctors`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/register`
- `POST /api/v1/appointments/book`
- `GET /api/v1/appointments/doctor/today`
- `GET /api/v1/appointments/patient`
- `PATCH /api/v1/appointments/<id>/status`
- `GET /api/v1/metrics/throughput/week`
