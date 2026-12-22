import { useEffect, useState } from "react";
import { api } from "../api";
import { fmt } from "../lib/describe";

const W = 520, H = 190, PAD = { l: 44, r: 12, t: 12, b: 28 };

function Chart({ series }) {
  const pts = series.points;
  const values = pts.map((p) => p.value);
  const lo = series.range?.low, hi = series.range?.high;
  const all = [...values, ...(lo != null ? [lo] : []), ...(hi != null ? [hi] : [])];
  let min = Math.min(...all), max = Math.max(...all);
  if (min === max) { min -= 1; max += 1; }
  const padv = (max - min) * 0.12;
  min -= padv; max += padv;
  const x = (i) => PAD.l + (pts.length === 1 ? (W - PAD.l - PAD.r) / 2 : (i / (pts.length - 1)) * (W - PAD.l - PAD.r));
  const y = (v) => PAD.t + (1 - (v - min) / (max - min)) * (H - PAD.t - PAD.b);
  const path = pts.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(" ");
  const desc = `${series.name}: ${pts.map((p) => `${p.date} ${fmt(p.value)}`).join(", ")} ${series.unit}`;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={desc}>
      {(lo != null || hi != null) && (
        <rect x={PAD.l} width={W - PAD.l - PAD.r}
          y={hi != null ? y(hi) : PAD.t} height={Math.max(2, (lo != null ? y(lo) : H - PAD.b) - (hi != null ? y(hi) : PAD.t))}
          fill="#9bd3a8" opacity=".45" />
      )}
      <line x1={PAD.l} x2={PAD.l} y1={PAD.t} y2={H - PAD.b} stroke="#9fb0b8" />
      <line x1={PAD.l} x2={W - PAD.r} y1={H - PAD.b} y2={H - PAD.b} stroke="#9fb0b8" />
      <text x={PAD.l - 6} y={y(max - padv) + 4} textAnchor="end">{fmt(+(max - padv).toPrecision(3))}</text>
      <text x={PAD.l - 6} y={y(min + padv) + 4} textAnchor="end">{fmt(+(min + padv).toPrecision(3))}</text>
      {pts.length > 1 && <path d={path} fill="none" stroke="#0f766e" strokeWidth="2" />}
      {pts.map((p, i) => (
        <g key={p.record_id + i}>
          <circle cx={x(i)} cy={y(p.value)} r="5" fill={p.status === "normal" ? "#17663a" : p.status === "unclassified" ? "#4b5d66" : "#b54708"} stroke="#fff" strokeWidth="2">
            <title>{`${p.date}: ${fmt(p.value)} ${series.unit}`}</title>
          </circle>
          <text x={x(i)} y={H - 10} textAnchor="middle">{p.date.slice(2)}</text>
        </g>
      ))}
    </svg>
  );
}

export default function Trends({ profileId }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    api.trends(profileId).then((d) => live && setData(d)).catch((e) => live && setError(e.message));
    return () => { live = false; };
  }, [profileId]);

  if (error) return <div className="banner error" role="alert">{error}</div>;
  if (!data) return <p className="muted">Loading…</p>;
  if (!data.tests.length) return <div className="card"><h2>Trends</h2><p className="muted">Trends appear once you have lab results from reports for this person. Upload two or more reports to see how values change.</p></div>;
  return (
    <section aria-labelledby="tr">
      <h2 id="tr">Trends</h2>
      <p className="muted">Green band = expected range. Dots outside it are orange. Values are converted to one unit so reports from different labs line up.</p>
      {data.tests.map((s) => (
        <div className="card trend" key={s.test_id}>
          <h3>{s.name} <span className="muted small">({s.unit})</span></h3>
          {s.points.length < 2 && <p className="hint">One result so far. Upload another report to see a trend.</p>}
          <Chart series={s} />
        </div>
      ))}
    </section>
  );
}
