import { useState } from "react";
import { api } from "../api";
import { downloadBlob } from "../lib/pdf";

export default function Account({ user, onSignedOut }) {
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const [pw, setPw] = useState("");
  const [confirming, setConfirming] = useState(false);

  async function run(fn) {
    setMsg(""); setError("");
    try { await fn(); } catch (e) { setError(e.message); }
  }

  return (
    <section className="card stack" aria-labelledby="acc">
      <h2 id="acc">Account and privacy</h2>
      <p>Signed in as <b>{user.email}</b></p>
      {msg && <div className="banner ok" role="status">{msg}</div>}
      {error && <div className="banner error" role="alert">{error}</div>}
      <div className="row">
        <button className="btn secondary" onClick={() => run(async () => { downloadBlob(await api.exportData(), "medimitra-export.json"); setMsg("Your data was downloaded."); })}>
          Download all my data
        </button>
        <button className="btn secondary" onClick={() => run(async () => { await api.logoutAll(); onSignedOut(); })}>
          Sign out everywhere
        </button>
      </div>
      <hr style={{ border: 0, borderTop: "1px solid var(--border)", width: "100%" }} />
      <h3>Delete my account</h3>
      <p className="muted">Permanently deletes your account, every profile and every record. This cannot be undone.</p>
      {!confirming ? (
        <button className="btn danger secondary" onClick={() => setConfirming(true)}>Delete my account…</button>
      ) : (
        <form className="stack" onSubmit={(e) => { e.preventDefault(); run(async () => { await api.deleteAccount(pw); setPw(""); onSignedOut(); }); }}>
          <div className="field">
            <label htmlFor="delpw">Enter your password to confirm</label>
            <input id="delpw" type="password" autoComplete="current-password" required value={pw} onChange={(e) => setPw(e.target.value)} />
          </div>
          <div className="row">
            <button className="btn danger">Delete everything</button>
            <button type="button" className="btn secondary" onClick={() => { setConfirming(false); setPw(""); }}>Cancel</button>
          </div>
        </form>
      )}
    </section>
  );
}
