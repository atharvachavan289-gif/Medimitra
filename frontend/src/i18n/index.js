import STRINGS from "./strings.json";

export const LANGUAGES = Object.keys(STRINGS);

export const NATIVE_NAMES = {
  English: "English",
  Hindi: "हिन्दी",
  Marathi: "मराठी",
  Gujarati: "ગુજરાતી",
  Bengali: "বাংলা",
  Tamil: "தமிழ்",
  Telugu: "తెలుగు",
  Kannada: "ಕನ್ನಡ",
  Malayalam: "മലയാളം",
  Punjabi: "ਪੰਜਾਬੀ",
};

export const SPEECH_CODES = {
  English: "en-IN", Hindi: "hi-IN", Marathi: "mr-IN", Gujarati: "gu-IN", Bengali: "bn-IN",
  Tamil: "ta-IN", Telugu: "te-IN", Kannada: "kn-IN", Malayalam: "ml-IN", Punjabi: "pa-IN",
};

/** Look up a UI string in `lang`, falling back to English. {name} placeholders are filled from `vars`. */
export function t(lang, key, vars) {
  const table = STRINGS[lang] || STRINGS.English;
  const text = table[key] ?? STRINGS.English[key] ?? key;
  if (!vars) return text;
  return text.replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? ""));
}

export { STRINGS };
