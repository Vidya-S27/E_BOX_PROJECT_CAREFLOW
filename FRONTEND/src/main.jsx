import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Activity,
  CalendarDays,
  CheckCircle2,
  Clock3,
  DoorOpen,
  LogOut,
  PlayCircle,
  UserRoundX,
  Users,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import './styles.css';

const API_BASE = 'http://127.0.0.1:8000/api/v1';
const TIME_SLOTS = ['09:00-09:30', '09:30-10:00', '10:00-10:30', '10:30-11:00', '11:30-12:00', '14:00-14:30'];

function api(path, options = {}) {
  const token = localStorage.getItem('careflow_token');
  return fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: token } : {}),
      ...options.headers,
    },
  }).then(async (response) => {
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || 'Request failed');
    }
    return data;
  });
}

function App() {
  const [session, setSession] = useState(() => {
    const user = localStorage.getItem('careflow_user');
    const token = localStorage.getItem('careflow_token');
    return user && token ? { user: JSON.parse(user), token } : null;
  });

  const logout = () => {
    localStorage.removeItem('careflow_user');
    localStorage.removeItem('careflow_token');
    setSession(null);
  };

  if (!session) {
    return <ClinicPortalAuth onLogin={setSession} />;
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <span className="eyebrow">CareFlow</span>
          <h1>{session.user.role === 'doctor' ? 'Doctor Dashboard' : 'Patient Dashboard'}</h1>
        </div>
        <button className="ghost-button" onClick={logout} title="Sign out">
          <LogOut size={18} />
          <span>Sign out</span>
        </button>
      </header>
      {session.user.role === 'doctor' ? <DoctorDashboard user={session.user} /> : <PatientDashboard user={session.user} />}
    </div>
  );
}

function ClinicPortalAuth({ onLogin }) {
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('patient@careflow.test');
  const [password, setPassword] = useState('patient123');
  const [fullName, setFullName] = useState('');
  const [role, setRole] = useState('doctor');
  const [specialty, setSpecialty] = useState('');
  const [roomNumber, setRoomNumber] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setLoading(true);
    setError('');
    try {
      const payload = mode === 'login'
        ? { email, password }
        : {
            email,
            password,
            full_name: fullName,
            role,
            specialty: role === 'doctor' ? specialty : '',
            room_number: role === 'doctor' ? roomNumber : '',
          };
      const session = await api(mode === 'login' ? '/auth/login' : '/auth/register', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      localStorage.setItem('careflow_token', session.token);
      localStorage.setItem('careflow_user', JSON.stringify(session.user));
      onLogin(session);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="auth-layout">
      <section className="auth-panel">
        <span className="eyebrow">CareFlow Clinic Portal</span>
        <h1>Appointment and live queue operations</h1>
        <div className="auth-toggle" aria-label="Authentication mode">
          <button type="button" className={mode === 'login' ? 'active' : ''} onClick={() => setMode('login')}>
            Sign in
          </button>
          <button type="button" className={mode === 'register' ? 'active' : ''} onClick={() => setMode('register')}>
            Register
          </button>
        </div>
        <form onSubmit={handleSubmit} className="auth-form">
          {mode === 'register' && (
            <>
              <label>
                Full name
                <input value={fullName} onChange={(event) => setFullName(event.target.value)} placeholder="Dr. Your Name" />
              </label>
              <label>
                Account type
                <select value={role} onChange={(event) => setRole(event.target.value)}>
                  <option value="doctor">Doctor</option>
                  <option value="patient">Patient</option>
                </select>
              </label>
              {role === 'doctor' && (
                <div className="register-grid">
                  <label>
                    Specialty
                    <input value={specialty} onChange={(event) => setSpecialty(event.target.value)} placeholder="Dermatology" />
                  </label>
                  <label>
                    Room number
                    <input value={roomNumber} onChange={(event) => setRoomNumber(event.target.value)} placeholder="C-301" />
                  </label>
                </div>
              )}
            </>
          )}
          <label>
            Email
            <input value={email} onChange={(event) => setEmail(event.target.value)} />
          </label>
          <label>
            Password
            <input type="password" value={password} onChange={(event) => setPassword(event.target.value)} />
          </label>
          {error && <p className="error">{error}</p>}
          <button className="primary-button" disabled={loading}>
            {loading ? 'Please wait...' : mode === 'login' ? 'Sign in' : 'Create account'}
          </button>
        </form>
        {mode === 'login' && (
          <div className="login-hints">
            <button type="button" onClick={() => { setEmail('patient@careflow.test'); setPassword('patient123'); }}>Patient demo</button>
            <button type="button" onClick={() => { setEmail('doctor@careflow.test'); setPassword('doctor123'); }}>Doctor demo</button>
          </div>
        )}
      </section>
    </main>
  );
}

function PatientDashboard({ user }) {
  const [appointments, setAppointments] = useState([]);
  const [message, setMessage] = useState('');

  async function loadAppointments() {
    const data = await api('/appointments/patient');
    setAppointments(data.appointments);
  }

  useEffect(() => {
    loadAppointments().catch((err) => setMessage(err.message));
    const timer = setInterval(() => {
      loadAppointments().catch((err) => setMessage(err.message));
    }, 10000);
    return () => clearInterval(timer);
  }, []);

  const nextAppointment = appointments[0];

  return (
    <main className="dashboard-grid patient-grid">
      <section className="panel queue-hero">
        <div>
          <span className="eyebrow">Welcome, {user.full_name}</span>
          <h2>Your live queue position</h2>
        </div>
        {nextAppointment ? (
          <div className="queue-badge">
            <span>#{nextAppointment.queue_number}</span>
            <small>{nextAppointment.status}</small>
          </div>
        ) : (
          <p className="empty-state">No upcoming appointments yet.</p>
        )}
      </section>

      <PhysicianBookingForm onBooked={loadAppointments} />

      <section className="panel span-two">
        <div className="section-title">
          <CalendarDays size={20} />
          <h2>Upcoming appointments</h2>
        </div>
        {message && <p className="error">{message}</p>}
        <div className="appointment-list">
          {appointments.map((appointment) => (
            <article className="appointment-card" key={appointment.id}>
              <div>
                <strong>{appointment.doctor_name}</strong>
                <span>{appointment.specialty}</span>
              </div>
              <div>
                <DoorOpen size={16} />
                Room {appointment.room_number}
              </div>
              <div>
                <Clock3 size={16} />
                {appointment.appointment_date} at {appointment.time_slot}
              </div>
              <b>Queue #{appointment.queue_number}</b>
            </article>
          ))}
        </div>
      </section>
    </main>
  );
}

function PhysicianBookingForm({ onBooked }) {
  const [doctors, setDoctors] = useState([]);
  const [doctorId, setDoctorId] = useState('');
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [slot, setSlot] = useState(TIME_SLOTS[0]);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    api('/doctors').then((data) => {
      setDoctors(data.doctors);
      setDoctorId(data.doctors[0]?.id || '');
    });
  }, []);

  async function bookAppointment(event) {
    event.preventDefault();
    setNotice('');
    try {
      const data = await api('/appointments/book', {
        method: 'POST',
        body: JSON.stringify({ doctor_id: Number(doctorId), appointment_date: date, time_slot: slot }),
      });
      setNotice(`Booked queue #${data.appointment.queue_number}`);
      onBooked();
    } catch (err) {
      setNotice(err.message);
    }
  }

  return (
    <section className="panel">
      <div className="section-title">
        <Users size={20} />
        <h2>Physician booking</h2>
      </div>
      <form className="booking-form" onSubmit={bookAppointment}>
        <label>
          Doctor
          <select value={doctorId} onChange={(event) => setDoctorId(event.target.value)}>
            {doctors.map((doctor) => (
              <option key={doctor.id} value={doctor.id}>
                {doctor.name} - {doctor.specialty} - Room {doctor.room_number}
              </option>
            ))}
          </select>
        </label>
        <label>
          Date
          <input type="date" value={date} onChange={(event) => setDate(event.target.value)} />
        </label>
        <div className="slot-grid">
          {TIME_SLOTS.map((timeSlot) => (
            <button
              key={timeSlot}
              type="button"
              className={slot === timeSlot ? 'slot active' : 'slot'}
              onClick={() => setSlot(timeSlot)}
            >
              {timeSlot}
            </button>
          ))}
        </div>
        <button className="primary-button">Book new appointment</button>
        {notice && <p className="notice">{notice}</p>}
      </form>
    </section>
  );
}

function DoctorDashboard({ user }) {
  const [appointments, setAppointments] = useState([]);
  const [throughput, setThroughput] = useState([]);
  const [error, setError] = useState('');

  async function refresh() {
    const [worklist, metricData] = await Promise.all([
      api('/appointments/doctor/today'),
      api('/metrics/throughput/week'),
    ]);
    setAppointments(worklist.appointments);
    setThroughput(metricData.throughput);
  }

  useEffect(() => {
    refresh().catch((err) => setError(err.message));
  }, []);

  const active = useMemo(
    () => appointments.find((appointment) => appointment.status === 'serving') || appointments.find((appointment) => appointment.status === 'scheduled'),
    [appointments],
  );

  return (
    <main className="dashboard-grid">
      <section className="panel active-patient">
        <span className="eyebrow">Today with {user.full_name}</span>
        <h2>{active ? active.patient_name : 'No active patients'}</h2>
        {active && (
          <div className="active-meta">
            <span>Queue #{active.queue_number}</span>
            <span>{active.time_slot}</span>
            <span>{active.status}</span>
          </div>
        )}
      </section>

      <section className="panel chart-panel">
        <div className="section-title">
          <Activity size={20} />
          <h2>Weekly throughput</h2>
        </div>
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={throughput}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="day" />
            <YAxis allowDecimals={false} />
            <Tooltip />
            <Bar dataKey="completed" fill="#1f8a70" radius={[6, 6, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </section>

      <LiveQueueConsole appointments={appointments} onRefresh={refresh} error={error} />
    </main>
  );
}

function LiveQueueConsole({ appointments, onRefresh, error }) {
  async function updateStatus(id, status) {
    await api(`/appointments/${id}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    });
    onRefresh();
  }

  return (
    <section className="panel span-two">
      <div className="section-title">
        <CheckCircle2 size={20} />
        <h2>Live queue console</h2>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="worklist">
        <div className="worklist-header">
          <span>Queue</span>
          <span>Patient</span>
          <span>Slot</span>
          <span>Status</span>
          <span>Actions</span>
        </div>
        {appointments.map((appointment) => (
          <div className={appointment.status === 'serving' ? 'worklist-row serving' : 'worklist-row'} key={appointment.id}>
            <b>#{appointment.queue_number}</b>
            <span>{appointment.patient_name}</span>
            <span>{appointment.time_slot}</span>
            <span>{appointment.status}</span>
            <div className="row-actions">
              <button title="Begin Consultation" onClick={() => updateStatus(appointment.id, 'serving')}>
                <PlayCircle size={16} />
              </button>
              <button title="Conclude Visit" onClick={() => updateStatus(appointment.id, 'completed')}>
                <CheckCircle2 size={16} />
              </button>
              <button title="Mark No-Show" onClick={() => updateStatus(appointment.id, 'absent')}>
                <UserRoundX size={16} />
              </button>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

createRoot(document.getElementById('root')).render(<App />);
