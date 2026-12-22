import { t } from "../i18n";

const SLOT_KEYS = { morning: "sl_morning", afternoon: "sl_afternoon", evening: "sl_evening", night: "sl_night" };
export const SLOT_ORDER = ["morning", "afternoon", "evening", "night"];

/** 14.2 -> "14.2", 11.8000001 -> "11.8", 11800 -> "11,800" (digits stay Western for clinical clarity). */
export function fmt(n) {
  if (n === null || n === undefined || Number.isNaN(n)) return "";
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 }).format(n);
}

/** A converted value (e.g. mmol/L -> mg/dL): round sensibly so 168.283 shows as 168. */
export function fmtConv(n) {
  if (n === null || n === undefined || Number.isNaN(n)) return "";
  const a = Math.abs(n);
  const digits = a >= 100 ? 0 : a >= 10 ? 1 : 2;
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: digits }).format(n);
}

export function qtyText(qty) {
  if (qty === 0.5) return "½";
  if (qty === 0.25) return "¼";
  if (qty === 0.75) return "¾";
  return fmt(qty);
}

export function slotLabel(lang, slot) {
  return t(lang, SLOT_KEYS[slot] || "sl_morning");
}

export function timingLabel(lang, timing) {
  return timing ? t(lang, "tm_" + timing) : "";
}

/** Plain-text description of a schedule, used by the speech feature and the PDF. */
export function scheduleSummary(lang, sched) {
  if (!sched) return "";
  if (sched.prn) return [t(lang, "prn"), timingLabel(lang, sched.timing)].filter(Boolean).join(", ");
  if (!sched.recognized) return t(lang, "sched_unclear");
  const parts = [];
  if (sched.slots?.length) {
    parts.push(sched.slots.map((s) => `${slotLabel(lang, s.time)} ${qtyText(s.qty)}`).join(", "));
  } else if (sched.per_day) {
    parts.push(t(lang, "tabs", { n: qtyText(sched.per_day) }));
  }
  if (sched.timing) parts.push(timingLabel(lang, sched.timing));
  if (sched.duration_days) parts.push(t(lang, "days", { n: sched.duration_days }));
  return parts.join(" · ");
}

export function rangeText(range) {
  if (!range || (range.low == null && range.high == null)) return "";
  const unit = range.unit ? " " + range.unit : "";
  if (range.low != null && range.high != null) return `${fmt(range.low)} – ${fmt(range.high)}${unit}`;
  if (range.high != null) return `< ${fmt(range.high)}${unit}`;
  return `> ${fmt(range.low)}${unit}`;
}

export const STATUS_KEY = { low: "st_low", normal: "st_normal", high: "st_high" };

export function statusLabel(lang, status) {
  return t(lang, STATUS_KEY[status] || "st_unchecked");
}

export const SEVERITY_KEY = { critical: "sv_critical", high: "sv_high", moderate: "sv_moderate", low: "sv_low" };

export const NOTE_KEY = {
  name_unknown: "n_unknown",
  name_approximate: "n_approx",
  hard_to_read: "n_hard",
  strength_inferred: "n_strength",
  schedule_unclear: "sched_unclear",
};

/** Notes that mean "please check this against the paper". */
export const REVIEW_NOTES = new Set(["name_unknown", "name_approximate", "hard_to_read", "strength_inferred",
  "schedule_unclear", "unit_unrecognized", "not_in_catalog"]);

/** Position (0-100) of a value on a track that shows the expected range as a band. */
export function rangeBar(value, low, high) {
  if (value == null || (low == null && high == null)) return null;
  let min;
  let max;
  if (low != null && high != null) {
    const span = high - low || 1;
    min = low - span * 0.6;
    max = high + span * 0.6;
  } else if (high != null) {
    min = 0;
    max = high * 1.6;
  } else {
    min = low * 0.4;
    max = low * 1.6;
  }
  const pct = (v) => Math.max(2, Math.min(98, ((v - min) / (max - min)) * 100));
  const from = low != null ? pct(low) : 0;
  const to = high != null ? pct(high) : 100;
  return { dot: pct(value), from, to };
}
