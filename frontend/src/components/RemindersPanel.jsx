import { useState } from "react";
import { api } from "../api";
import { t } from "../i18n";
import { downloadBlob } from "../lib/pdf";

const INTERVALS = [1, 2, 3, 4, 6, 12];

/** Recurring "test due" reminders. The person (or their doctor) chooses the interval;
 *  the app never decides how often a test is needed. */
export default function RemindersPanel({ tests, lang, onMedicineCalendar }) {
  const [picked, setPicked] = useState({}); // test name -> months
  const [msg, setMsg] = useState("");
  const names = [...new Set(tests.map((x) => x.name))];
  const shown = Object.fromEntries(tests.map((x) => [x.name, x.name_local || x.name]));
  const chosen = Object.entries(picked);

  async function download() {
    setMsg("");
    try {
      const body = { language: lang, reminders: chosen.map(([test, every_months]) => ({ test, every_months: Number(every_months) })) };
      downloadBlob(await api.testReminders(body), "medimitra-test-reminders.ics");
    } catch (e) {
      setMsg(e.message);
    }
  }

  return (
    <div className="stack">
      <div className="card" style={{ marginBottom: 0 }}>
        <h3>{t(lang, "rem_med_title")}</h3>
        <p className="muted small">{t(lang, "rem_med_body")}</p>
        <button className="btn secondary small" onClick={onMedicineCalendar}>{t(lang, "rem_med_btn")}</button>
      </div>

      <div className="card" style={{ marginBottom: 0 }}>
        <h3>{t(lang, "rem_test_title")}</h3>
        <p className="muted small">{t(lang, "rem_test_body")} {t(lang, "rem_test_example")}</p>
        {names.length === 0 && <p className="muted small">{t(lang, "rem_none")}</p>}
        <div className="remind-list">
          {names.map((n) => (
            <div key={n} className="remind-row">
              <label className="check">
                <input type="checkbox" checked={n in picked}
                  onChange={(e) => setPicked((cur) => { const next = { ...cur }; if (e.target.checked) next[n] = 3; else delete next[n]; return next; })} />
                {shown[n]}
              </label>
              {n in picked && (
                <select aria-label={`How often: ${n}`} value={picked[n]} onChange={(e) => setPicked({ ...picked, [n]: e.target.value })}>
                  {INTERVALS.map((m) => <option key={m} value={m}>{t(lang, "rem_every", { n: m })}</option>)}
                </select>
              )}
            </div>
          ))}
        </div>
        {msg && <div className="banner error small" role="alert">{msg}</div>}
        <button className="btn secondary small" disabled={!chosen.length} onClick={download}>{t(lang, "rem_test_btn")}</button>
      </div>

      <p className="hint">{t(lang, "rem_note")}</p>
    </div>
  );
}
