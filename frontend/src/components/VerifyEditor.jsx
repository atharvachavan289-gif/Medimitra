import { useState } from "react";
import { t } from "../i18n";

const MED_FIELDS = [
  ["name", "Medicine"], ["strength", "Strength"], ["frequency", "How often"],
  ["duration", "For how long"], ["timing_note", "Timing"],
];
const TEST_FIELDS = [["name", "Test"], ["value", "Result"], ["unit", "Unit"], ["reference_range", "Printed range"]];

const blankMed = () => ({ name: "", strength: null, frequency: null, duration: null, timing_note: null, purpose_en: null, legibility: "clear" });
const blankTest = () => ({ name: "", value: null, unit: null, reference_range: null });

/** Lets the person correct what was read before it is trusted. Nothing is sent until "Re-check". */
export default function VerifyEditor({ rows, imageUrl, lang, busy, onRecheck, onCancel, error }) {
  const [meds, setMeds] = useState(() => rows.medicines.map((m) => ({ ...m })));
  const [tests, setTests] = useState(() => rows.tests.map((x) => ({ ...x })));
  const [title, setTitle] = useState("");

  const setMed = (i, k, v) => setMeds(meds.map((m, j) => (j === i ? { ...m, [k]: v, ...(k === "name" ? { legibility: "clear" } : {}) } : m)));
  const setTest = (i, k, v) => setTests(tests.map((x, j) => (j === i ? { ...x, [k]: v } : x)));

  function submit(e) {
    e.preventDefault();
    const clean = (o) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, typeof v === "string" ? (v.trim() || null) : v]));
    onRecheck({
      medicines: meds.map(clean).filter((m) => m.name),
      tests: tests.map(clean).filter((x) => x.name),
      report_date: rows.report_date || null,
      ...(title.trim() ? { title: title.trim() } : {}),
    });
  }

  return (
    <form className={"verify" + (imageUrl ? " with-image" : "")} onSubmit={submit}>
      {imageUrl && <div><img className="preview" src={imageUrl} alt="The document you uploaded" /></div>}
      <div className="stack">
        <div className="card">
          <h2>Check what was read</h2>
          <p className="muted">Compare with your original. Fix anything that is wrong, then press Re-check: the safety checks and lab ranges run again on your corrected values. Yellow boxes were hard to read.</p>
          <div className="field">
            <label htmlFor="vt">Title</label>
            <input id="vt" type="text" maxLength={60} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Leave empty to keep the current title" />
          </div>
        </div>

        <div className="card">
          <div className="row between"><h3>{t(lang, "sec_medicines")}</h3>
            <button type="button" className="btn secondary small" onClick={() => setMeds([...meds, blankMed()])}>Add medicine</button></div>
          <div className="table-wrap">
            <table className="edit-table">
              <thead><tr>{MED_FIELDS.map(([k, l]) => <th key={k}>{l}</th>)}<th><span className="sr-only">Remove</span></th></tr></thead>
              <tbody>
                {meds.map((m, i) => (
                  <tr key={i} className={m.legibility === "uncertain" ? "uncertain" : ""}>
                    {MED_FIELDS.map(([k, l]) => (
                      <td key={k}><input type="text" aria-label={`${l}, row ${i + 1}`} maxLength={k === "name" ? 80 : 40}
                        value={m[k] ?? ""} onChange={(e) => setMed(i, k, e.target.value)} /></td>
                    ))}
                    <td><button type="button" className="btn danger secondary small" aria-label={`Remove medicine row ${i + 1}`}
                      onClick={() => setMeds(meds.filter((_, j) => j !== i))}>✕</button></td>
                  </tr>
                ))}
                {!meds.length && <tr><td colSpan={6} className="muted">No medicines found.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div className="row between"><h3>{t(lang, "sec_tests")}</h3>
            <button type="button" className="btn secondary small" onClick={() => setTests([...tests, blankTest()])}>Add test</button></div>
          <div className="table-wrap">
            <table className="edit-table">
              <thead><tr>{TEST_FIELDS.map(([k, l]) => <th key={k}>{l}</th>)}<th><span className="sr-only">Remove</span></th></tr></thead>
              <tbody>
                {tests.map((x, i) => (
                  <tr key={i}>
                    {TEST_FIELDS.map(([k, l]) => (
                      <td key={k}><input type="text" aria-label={`${l}, row ${i + 1}`} maxLength={k === "name" ? 80 : 40}
                        value={x[k] ?? ""} onChange={(e) => setTest(i, k, e.target.value)} /></td>
                    ))}
                    <td><button type="button" className="btn danger secondary small" aria-label={`Remove test row ${i + 1}`}
                      onClick={() => setTests(tests.filter((_, j) => j !== i))}>✕</button></td>
                  </tr>
                ))}
                {!tests.length && <tr><td colSpan={5} className="muted">No lab tests found.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>

        {error && <div className="banner error" role="alert">{error}</div>}
        <div className="row">
          <button className="btn" disabled={busy}>{busy ? "Checking…" : "Re-check"}</button>
          <button type="button" className="btn secondary" onClick={onCancel}>Back to report</button>
        </div>
      </div>
    </form>
  );
}
