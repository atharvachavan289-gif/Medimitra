import { SPEECH_CODES, t } from "../i18n";
import { fmt, scheduleSummary, statusLabel } from "./describe";

export function speechSupported() {
  return typeof window !== "undefined" && "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
}

/** The text read aloud: medicines with timing, safety alerts, and out-of-range tests. */
export function buildSpeech(record, lang) {
  const a = record.analysis;
  const lines = [];
  if (a.warnings?.length) {
    lines.push(t(lang, "sec_alerts") + ".");
    for (const w of a.warnings) lines.push(`${w.drugs.join(", ")}. ${w.title}. ${w.recommendation}`);
  }
  if (a.medicines?.length) {
    lines.push(t(lang, "sec_medicines") + ".");
    for (const m of a.medicines) {
      lines.push([m.primary_name, m.strength, scheduleSummary(lang, m.schedule), m.purpose].filter(Boolean).join(", ") + ".");
    }
  }
  const odd = (a.tests || []).filter((x) => x.status === "low" || x.status === "high");
  if (odd.length) {
    lines.push(t(lang, "tests_out", { n: odd.length }));
    for (const x of odd) lines.push(`${x.name_local || x.name}: ${fmt(x.value)} ${x.unit || ""}, ${statusLabel(lang, x.status)}.`);
  }
  lines.push(t(lang, "disclaimer"));
  return lines.join(" ");
}

/** Returns "ok" | "unsupported" | "no_voice". */
export function speak(text, lang, onEnd) {
  if (!speechSupported()) return "unsupported";
  const synth = window.speechSynthesis;
  const code = SPEECH_CODES[lang] || "en-IN";
  const voices = synth.getVoices();
  const voice = voices.find((v) => v.lang === code) || voices.find((v) => v.lang.startsWith(code.split("-")[0]));
  if (voices.length && !voice) return "no_voice";
  synth.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = code;
  if (voice) u.voice = voice;
  u.rate = 0.9;
  u.onend = onEnd;
  u.onerror = onEnd;
  synth.speak(u);
  return "ok";
}

export function stopSpeech() {
  if (speechSupported()) window.speechSynthesis.cancel();
}
