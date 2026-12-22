import { useState } from "react";
import { api } from "../api";

const EMPTY = { name: "", sex: "", birth_year: "", allergies: "" };

function toForm(p) {
  return { name: p.name, sex: p.sex || "", birth_year: p.birth_year ?? "", allergies: (p.allergies || []).join(", ") };
}

function toBody(f) {
  return {
    name: f.name.trim(),
    sex: f.sex || null,
    birth_year: f.birth_year === "" ? null : Number(f.birth_year),
    allergies: f.allergies.split(",").map((s) => s.trim()).filter(Boolean),
  };
}

export default function ProfilePanel({ profiles, selectedId, onSelect, onChanged }) {
  const [editing, setEditing] = useState(null); // null | "new" | profile id
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function startNew() { setForm(EMPTY); setEditing("new"); setError(""); }
  function startEdit(p) { setForm(toForm(p)); setEditing(p.id); setError(""); }

  async function save(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const body = toBody(form);
      const saved = editing === "new" ? await api.createProfile(body) : await api.updateProfile(editing, body);
      setEditing(null);
      await onChanged(saved.id);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function remove(p) {
    if (!window.confirm(`Delete "${p.name}" and every record saved for this person? This cannot be undone.`)) return;
    try {
      await api.deleteProfile(p.id);
      await onChanged(null);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section className="card stack" aria-labelledby="prof-title">
      <div className="row between">
        <h2 id="prof-title">Family profiles</h2>
        {profiles.length < 10 && editing === null && <button className="btn secondary small" onClick={startNew}>Add person</button>}
      </div>
      <p className="hint">Sex, age and allergies make the checks more accurate. They are stored encrypted. Allergies you add here are checked against every medicine, including old records.</p>
      {error && editing === null && <div className="banner error" role="alert">{error}</div>}

      {editing === null && (
        <ul className="stack" style={{ listStyle: "none", padding: 0, margin: 0 }}>
          {profiles.map((p) => (
            <li key={p.id} className="row between card" style={{ marginBottom: 0 }}>
              <div>
                <b>{p.name}</b>{" "}
                {p.id === selectedId && <span className="tag normal">selected</span>}
                <div className="small muted">
                  {[p.sex, p.birth_year && `born ${p.birth_year}`, p.allergies?.length && `allergic to ${p.allergies.join(", ")}`]
                    .filter(Boolean).join(" · ") || "No details added yet"}
                </div>
              </div>
              <div className="row">
                {p.id !== selectedId && <button className="btn secondary small" onClick={() => onSelect(p.id)}>Use</button>}
                <button className="btn secondary small" onClick={() => startEdit(p)}>Edit</button>
                {profiles.length > 1 && <button className="btn danger secondary small" onClick={() => remove(p)}>Delete</button>}
              </div>
            </li>
          ))}
        </ul>
      )}

      {editing !== null && (
        <form onSubmit={save} className="stack">
          <div className="field">
            <label htmlFor="pname">Name</label>
            <input id="pname" type="text" required maxLength={60} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </div>
          <div className="grid-2">
            <div className="field">
              <label htmlFor="psex">Sex (for lab ranges)</label>
              <select id="psex" value={form.sex} onChange={(e) => setForm({ ...form, sex: e.target.value })}>
                <option value="">Not set</option>
                <option value="female">Female</option>
                <option value="male">Male</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="pyear">Birth year</label>
              <input id="pyear" type="number" min="1900" max={new Date().getFullYear()} value={form.birth_year}
                onChange={(e) => setForm({ ...form, birth_year: e.target.value })} />
            </div>
          </div>
          <div className="field">
            <label htmlFor="pall">Medicine allergies</label>
            <input id="pall" type="text" maxLength={400} placeholder="e.g. penicillin, aspirin" value={form.allergies}
              onChange={(e) => setForm({ ...form, allergies: e.target.value })} />
            <p className="hint">Separate with commas.</p>
          </div>
          {error && <div className="banner error" role="alert">{error}</div>}
          <div className="row">
            <button className="btn" disabled={busy}>{busy ? "Saving…" : "Save"}</button>
            <button type="button" className="btn secondary" onClick={() => setEditing(null)}>Cancel</button>
          </div>
        </form>
      )}
    </section>
  );
}
