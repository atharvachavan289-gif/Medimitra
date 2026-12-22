import { useState } from "react";
import { api } from "../api";

export default function AuthPanel({ registrationOpen, demo, onSignedIn, onDemo }) {
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const user = mode === "login" ? await api.login(email, password) : await api.register(email, password);
      setPassword("");
      onSignedIn(user);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (demo) {
    return (
      <div className="card stack demo-card">
        <h2>Live demo</h2>
        <p>Run the full safety checks on a built-in sample prescription and lab report, then switch the report between 10 languages, listen to it, and download the reminders or a PDF.</p>
        <p className="muted">This public server is sample-only: sign-up, uploads and AI are switched off, so no personal data is collected or stored. To read your own prescriptions, run MediMitra yourself
          (<a href="https://github.com/atharvachavan289-gif/Medimitra" target="_blank" rel="noopener noreferrer">source and setup on GitHub</a>).</p>
        <div className="row"><button className="btn" onClick={onDemo}>Try the sample</button></div>
      </div>
    );
  }

  return (
    <div className="grid-2">
      <form className="card stack" onSubmit={submit} aria-labelledby="auth-title">
        <h2 id="auth-title">{mode === "login" ? "Sign in" : "Create your account"}</h2>
        <div className="field">
          <label htmlFor="email">Email</label>
          <input id="email" type="email" autoComplete="email" required maxLength={254} value={email}
            onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input id="password" type="password" required maxLength={128}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            value={password} onChange={(e) => setPassword(e.target.value)} />
          {mode === "register" && <p className="hint">At least 10 characters, mixing letters with numbers or symbols (for example three words and a number).</p>}
        </div>
        {error && <div className="banner error" role="alert">{error}</div>}
        <div className="row">
          <button className="btn" disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}</button>
          {(mode === "login" ? registrationOpen : true) && (
            <button type="button" className="btn secondary"
              onClick={() => { setMode(mode === "login" ? "register" : "login"); setError(""); }}>
              {mode === "login" ? "Create an account" : "I already have an account"}
            </button>
          )}
        </div>
        {!registrationOpen && mode === "login" && <p className="hint">New registrations are closed on this server.</p>}
      </form>

      <div className="card stack">
        <h2>Just looking?</h2>
        <p className="muted">Run the full checks on a built-in sample prescription and lab report. No account and no upload needed, and nothing is saved.</p>
        <button className="btn secondary" onClick={onDemo}>Try the sample</button>
        <p className="hint">Your data is encrypted before it is stored. Uploaded photos are read once and never kept.</p>
      </div>
    </div>
  );
}
