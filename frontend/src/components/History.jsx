import { useState } from "react";
import { api } from "../api";

export default function History({ records, onOpen, onChanged }) {
  const [error, setError] = useState("");
  async function remove(r) {
    if (!window.confirm("Delete this record permanently?")) return;
    try {
      await api.deleteRecord(r.id);
      onChanged();
    } catch (e) {
      setError(e.message);
    }
  }
  if (!records.length) return <div className="card"><h2>History</h2><p className="muted">Nothing saved for this person yet. Upload a document to get started.</p></div>;
  return (
    <section className="card" aria-labelledby="hist">
      <h2 id="hist">History</h2>
      {error && <div className="banner error" role="alert">{error}</div>}
      <div className="table-wrap">
        <table>
          <thead><tr><th>Document</th><th>Date</th><th>Medicines</th><th>Tests</th><th>Flags</th><th /></tr></thead>
          <tbody>
            {records.map((r) => (
              <tr key={r.id}>
                <td><button className="btn secondary small" onClick={() => onOpen(r.id)}>{r.title || "Document"}</button></td>
                <td>{r.report_date || new Date(r.created_at).toLocaleDateString()}</td>
                <td>{r.medicines}</td>
                <td>{r.tests}</td>
                <td>
                  {r.serious_warnings > 0 && <span className="tag critical">{r.serious_warnings} alert{r.serious_warnings > 1 ? "s" : ""}</span>}{" "}
                  {r.urgent > 0 && <span className="tag high">{r.urgent} urgent</span>}{" "}
                  {r.abnormal > 0 && <span className="tag moderate">{r.abnormal} out of range</span>}
                  {!r.serious_warnings && !r.urgent && !r.abnormal && <span className="tag normal">clear</span>}
                </td>
                <td><button className="btn danger secondary small" onClick={() => remove(r)} aria-label={`Delete ${r.title || "document"}`}>Delete</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
