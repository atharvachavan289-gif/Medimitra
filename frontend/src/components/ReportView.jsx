import { useMemo, useRef, useState } from "react";
import { api } from "../api";
import { t, NATIVE_NAMES } from "../i18n";
import {
  NOTE_KEY, REVIEW_NOTES, SEVERITY_KEY, SLOT_ORDER, fmt, fmtConv, qtyText, rangeBar, rangeText,
  scheduleSummary, slotLabel, statusLabel, timingLabel,
} from "../lib/describe";
import { buildSpeech, speak, speechSupported, stopSpeech } from "../lib/speech";
import { downloadBlob, exportElementToPdf } from "../lib/pdf";
import RemindersPanel from "./RemindersPanel";

// "Dolo 650" already carries its strength; do not print "Dolo 650 650 mg".
function doseName(m) {
  const num = (m.strength || "").match(/\d+(?:\.\d+)?/)?.[0];
  const inName = num && new RegExp(`(^|\\D)${num}(\\D|$)`).test(m.primary_name);
  return inName || !m.strength ? m.primary_name : `${m.primary_name} ${m.strength}`;
}

const SEV_ICON = { critical: "⛔", high: "⚠️", moderate: "⚠", low: "ℹ" };

function Alerts({ warnings, lang }) {
  if (!warnings.length) return <p className="banner ok">{t(lang, "no_alerts")}</p>;
  return (
    <div className="alerts">
      {warnings.map((w) => (
        <article key={w.id} className={"alert " + w.severity}>
          <h3>
            <span aria-hidden="true">{SEV_ICON[w.severity]}</span>
            <span className={"tag " + w.severity}>{t(lang, SEVERITY_KEY[w.severity])}</span>
            {w.title}
          </h3>
          <p className="drugs">{w.drugs.join(" + ")}</p>
          <p>{w.description}</p>
          <p className="todo">{t(lang, "what_to_do")}: {w.recommendation}</p>
        </article>
      ))}
    </div>
  );
}

function Medicines({ medicines, lang }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>{t(lang, "c_medicine")}</th><th>{t(lang, "c_strength")}</th>
            <th>{t(lang, "c_when")}</th><th>{t(lang, "c_purpose")}</th>
          </tr>
        </thead>
        <tbody>
          {medicines.map((m) => {
            const review = m.notes.filter((n) => REVIEW_NOTES.has(n));
            return (
              <tr key={m.id}>
                <td>
                  <b>{m.primary_name}</b>
                  {m.generics.length > 0 && m.primary_name.toLowerCase() !== m.display_name.toLowerCase() && (
                    <div className="small muted">{t(lang, "contains")}: {m.display_name}</div>
                  )}
                  {review.map((n) => <div key={n}><span className="tag review">{t(lang, NOTE_KEY[n])}</span></div>)}
                </td>
                <td>{m.strength || "—"}</td>
                <td>
                  <ScheduleCell sched={m.schedule} lang={lang} />
                </td>
                <td>
                  {m.purpose || <span className="muted">—</span>}
                  {m.purpose_source === "ai" && <div><span className="tag review">{t(lang, "ai_purpose")}</span></div>}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function ScheduleCell({ sched, lang }) {
  if (sched.prn || !sched.recognized || !sched.slots?.length) {
    return <span>{scheduleSummary(lang, sched) || "—"}</span>;
  }
  return (
    <div>
      <div className="slots">
        {sched.slots.map((s) => <span key={s.time} className="slot">{slotLabel(lang, s.time)} · {qtyText(s.qty)}</span>)}
      </div>
      <div className="small muted">
        {[timingLabel(lang, sched.timing), sched.duration_days && t(lang, "days", { n: sched.duration_days })].filter(Boolean).join(" · ")}
      </div>
    </div>
  );
}

function Timetable({ medicines, lang }) {
  const bySlot = useMemo(() => {
    const out = Object.fromEntries(SLOT_ORDER.map((s) => [s, []]));
    for (const m of medicines) {
      if (m.schedule.prn || !m.schedule.recognized) continue;
      for (const s of m.schedule.slots || []) {
        out[s.time]?.push(`${doseName(m)} × ${qtyText(s.qty)}`);
      }
    }
    return out;
  }, [medicines]);
  if (!SLOT_ORDER.some((s) => bySlot[s].length)) return null;
  return (
    <div className="timeline">
      {SLOT_ORDER.map((s) => (
        <div key={s} className="tl-col">
          <h3>{slotLabel(lang, s)}</h3>
          {bySlot[s].length ? <ul>{bySlot[s].map((x, i) => <li key={i}>{x}</li>)}</ul> : <span className="muted">—</span>}
        </div>
      ))}
    </div>
  );
}

function RangeBar({ test }) {
  // A range printed on the report is in the unit written on the report; the built-in range
  // is in the canonical unit. Compare like with like.
  const v = test.range?.source === "report" ? test.value : test.canonical_value;
  const bar = rangeBar(v, test.range?.low, test.range?.high);
  if (!bar) return null;
  return (
    <div className="rbar" aria-hidden="true">
      <span className="band" style={{ left: bar.from + "%", width: Math.max(2, bar.to - bar.from) + "%" }} />
      <span className={"dot " + test.status} style={{ left: bar.dot + "%" }} />
    </div>
  );
}

function TestRow({ x, lang }) {
  const range = x.range ? rangeText(x.range) : "";
  const abnormal = x.status === "low" || x.status === "high";
  const unitNote = x.notes.some((n) => n === "unit_assumed" || n === "unit_unrecognized");
  const more = x.measures || (abnormal && x.meaning);
  return (
    <tr className={abnormal ? "row-flag" : x.status === "normal" ? "is-normal" : ""}>
      <td>
        <b>{x.name_local || x.name}</b>
        {x.name_local && x.name_local !== x.name_as_written && <div className="small muted">{x.name_as_written}</div>}
        {x.notes.includes("not_in_catalog") && <span className="tag review">{t(lang, "n_unknown")}</span>}
        {x.notes.includes("name_approximate") && <span className="tag review">{t(lang, "n_approx")}</span>}
        {unitNote && <span className="tag review">{t(lang, "n_unit")}</span>}
        {x.urgent && <div className="banner error small" role="alert">{t(lang, "urgent")}</div>}
        {more && (
          <details className="more">
            <summary>{abnormal ? t(lang, "meaning_label") : t(lang, "measures_label")}</summary>
            {x.measures && <p><b>{t(lang, "measures_label")}:</b> {x.measures}</p>}
            {abnormal && x.meaning && <p><b>{t(lang, "meaning_label")}:</b> {x.meaning}</p>}
          </details>
        )}
      </td>
      <td className="nowrap">
        <b>{x.qualifier || ""}{x.value != null ? fmt(x.value) : x.value_text || "—"}</b> <span className="muted">{x.unit || ""}</span>
        {x.canonical_value != null && x.unit && x.canonical_unit && x.unit !== x.canonical_unit && (
          <div className="small muted">= {fmtConv(x.canonical_value)} {x.canonical_unit}</div>
        )}
      </td>
      <td>
        {range ? <>{range}<div className="small muted">{t(lang, x.range.source === "report" ? "range_report" : "range_general")}</div></> : <span className="muted">—</span>}
        <RangeBar test={x} />
      </td>
      <td><span className={"tag " + x.status}>{statusLabel(lang, x.status)}</span></td>
    </tr>
  );
}

function Tests({ tests, lang, onlyFlagged }) {
  const rows = useMemo(() => {
    const order = { high: 0, low: 0, unclassified: 1, non_numeric: 1, normal: 2 };
    return [...tests].sort((a, b) => (order[a.status] ?? 1) - (order[b.status] ?? 1) || (a.urgent === b.urgent ? 0 : a.urgent ? -1 : 1));
  }, [tests]);
  return (
    <div className="table-wrap">
      <table className={"compact" + (onlyFlagged ? " flagged-only" : "")}>
        <thead>
          <tr>
            <th>{t(lang, "c_test")}</th><th>{t(lang, "c_result")}</th>
            <th>{t(lang, "c_range")}</th><th>{t(lang, "c_status")}</th>
          </tr>
        </thead>
        <tbody>{rows.map((x) => <TestRow key={x.id} x={x} lang={lang} />)}</tbody>
      </table>
    </div>
  );
}

export default function ReportView({ record, lang, onLanguage, onEdit, busy, translationNote }) {
  const a = record.analysis;
  const s = a.summary;
  const sheet = useRef(null);
  const [speaking, setSpeaking] = useState(false);
  const [msg, setMsg] = useState("");
  const [working, setWorking] = useState("");
  const flagged = s.tests.low + s.tests.high + s.tests.unclassified;
  const firstTab = a.warnings.length ? "alerts" : a.medicines.length ? "meds" : "labs";
  const [tab, setTab] = useState(firstTab);
  const [onlyFlagged, setOnlyFlagged] = useState(flagged > 0);
  const [prevId, setPrevId] = useState(record.id);
  if (prevId !== record.id) { // a different record was opened
    setPrevId(record.id);
    setTab(firstTab);
    setOnlyFlagged(flagged > 0);
  }

  const notes = useMemo(() => {
    const all = new Set(a.tests.flatMap((x) => x.notes));
    const out = [];
    if (all.has("sex_not_set_wider_range")) out.push("n_sex_wider");
    if (all.has("child_ranges_not_supported")) out.push("n_child");
    else if (all.has("adult_ranges_assumed") || all.has("sex_not_set_wider_range")) out.push("adult_note");
    return out;
  }, [a.tests]);

  function readAloud() {
    setMsg("");
    if (speaking) { stopSpeech(); setSpeaking(false); return; }
    if (!speechSupported()) return setMsg("Your browser cannot read text aloud.");
    const r = speak(buildSpeech(record, lang), lang, () => setSpeaking(false));
    if (r === "no_voice") return setMsg(`No ${NATIVE_NAMES[lang]} voice is installed on this device. Add one in your system's speech settings.`);
    setSpeaking(true);
  }

  async function calendar() {
    setMsg("");
    setWorking("cal");
    try {
      const meds = record.rows.medicines.map((m) => ({
        name: m.name, strength: m.strength, frequency: m.frequency, duration: m.duration, timing_note: m.timing_note,
      }));
      downloadBlob(await api.calendar({ medicines: meds, language: lang }), "medimitra-reminders.ics");
    } catch (e) {
      setMsg(e.message);
    } finally {
      setWorking("");
    }
  }

  async function pdf() {
    setMsg("");
    setWorking("pdf");
    try {
      sheet.current.classList.add("exporting"); // show every tab and every test in the PDF
      await exportElementToPdf(sheet.current, "medimitra-report.pdf");
    } catch {
      setMsg("Could not create the PDF on this device.");
    } finally {
      sheet.current?.classList.remove("exporting");
      setWorking("");
    }
  }

  const tabs = [
    ["alerts", t(lang, "sec_alerts"), s.warnings],
    ["meds", t(lang, "sec_medicines"), s.medicines],
    ["labs", t(lang, "sec_tests"), s.tests.total],
    ["remind", t(lang, "tab_reminders"), ""],
  ].filter(([id, , n]) => n > 0 || id === "alerts" || id === "remind");

  return (
    <div>
      <div className="toolbar no-print">
        <select className="lang-select" aria-label="Report language" value={lang} disabled={busy} onChange={(e) => onLanguage(e.target.value)}>
          {Object.entries(NATIVE_NAMES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <button className="btn secondary small" onClick={readAloud}>{speaking ? "■ " + t(lang, "stop_reading") : "🔊 " + t(lang, "read_aloud")}</button>
        <button className="btn secondary small" onClick={calendar} disabled={working === "cal"}>{t(lang, "btn_ics")}</button>
        <button className="btn secondary small" onClick={pdf} disabled={working === "pdf"}>{working === "pdf" ? "Preparing…" : "PDF"}</button>
        {onEdit && <button className="btn secondary small" onClick={onEdit}>{t(lang, "btn_edit")}</button>}
      </div>
      {msg && <div className="banner warn" role="status">{msg}</div>}
      {translationNote && <div className="banner info small" role="status">{t(lang, "translated_partial")}</div>}

      <div className="report" ref={sheet}>
        <div className="report-head">
          <div>
            <h2>{record.title || "MediMitra"}</h2>
            <div className="muted small">
              {[a.patient?.name, a.patient?.age && `${a.patient.age}`, a.report_date].filter(Boolean).join(" · ")}
            </div>
          </div>
        </div>
        <div className="tiles">
          {[
            ["alerts", s.warnings, t(lang, "sec_alerts"), s.serious_warnings ? "bad" : ""],
            ["meds", s.medicines, t(lang, "sec_medicines"), ""],
            ["labs", flagged > 0 ? `${flagged} / ${s.tests.total}` : s.tests.total, t(lang, "sec_tests"), flagged ? "warn" : ""],
            ...(s.unchecked?.length ? [["alerts", s.unchecked.length, t(lang, "tile_unchecked"), "warn"]] : []),
          ].map(([id, n, label, cls]) => (
            <button key={label} type="button" className={"tile " + cls} disabled={!tabs.some((x) => x[0] === id)} onClick={() => setTab(id)}>
              <b>{n}</b>{label}
            </button>
          ))}
        </div>
        <p className="disclaimer" role="note">{t(lang, "disclaimer")}</p>
        {s.needs_review > 0 && <div className="banner warn small">{t(lang, "verify", { n: s.needs_review })}</div>}

        <div className="tabs no-print" role="tablist">
          {tabs.map(([id, label, n]) => (
            <button key={id} role="tab" aria-selected={tab === id} className="tab" onClick={() => setTab(id)}>
              {label} {n !== "" && <span className="count">{n}</span>}
            </button>
          ))}
        </div>

        {/* On screen only the selected tab shows; the PDF/print copy shows all three. */}
        <section className={"pane" + (tab === "alerts" ? " active" : "")} aria-label={t(lang, "sec_alerts")}>
          <h2 className="section-title print-only">{t(lang, "sec_alerts")}</h2>
          {s.unchecked?.length > 0 && (
            <div className="unchecked" role="alert">
              <h3>⚠ {t(lang, "unchecked_title", { n: s.unchecked.length })}</h3>
              <p>{t(lang, "unchecked_body", { names: s.unchecked.join(", ") })}</p>
            </div>
          )}
          <Alerts warnings={a.warnings} lang={lang} />
        </section>

        {a.medicines.length > 0 && (
          <section className={"pane" + (tab === "meds" ? " active" : "")} aria-label={t(lang, "sec_medicines")}>
            <h2 className="section-title print-only">{t(lang, "sec_medicines")}</h2>
            <Timetable medicines={a.medicines} lang={lang} />
            <Medicines medicines={a.medicines} lang={lang} />
          </section>
        )}

        {a.tests.length > 0 && (
          <section className={"pane" + (tab === "labs" ? " active" : "")} aria-label={t(lang, "sec_tests")}>
            <h2 className="section-title print-only">{t(lang, "sec_tests")}</h2>
            <div className="row between" style={{ marginBottom: ".4rem" }}>
              <span>{flagged > 0 ? t(lang, "tests_out", { n: flagged }) : t(lang, "tests_ok")}</span>
              <span className="seg no-print" role="group" aria-label="Filter">
                <button type="button" aria-pressed={onlyFlagged} onClick={() => setOnlyFlagged(true)}>{t(lang, "st_high")}/{t(lang, "st_low")} ({flagged})</button>
                <button type="button" aria-pressed={!onlyFlagged} onClick={() => setOnlyFlagged(false)}>{t(lang, "sec_tests")} ({s.tests.total})</button>
              </span>
            </div>
            {notes.map((k) => <div key={k} className="note-line">ⓘ {t(lang, k)}</div>)}
            <Tests tests={a.tests} lang={lang} onlyFlagged={onlyFlagged} />
          </section>
        )}
        <section className={"pane no-print" + (tab === "remind" ? " active" : "")} aria-label={t(lang, "tab_reminders")}>
          <RemindersPanel tests={a.tests} lang={lang} onMedicineCalendar={calendar} />
        </section>
      </div>
    </div>
  );
}
