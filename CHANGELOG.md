# Changelog

## 2.3.0 - public sample-only demo and screenshots

- New `DEMO_MODE`: sign-up, uploads and the AI key are switched off, secrets are throw-away, and the same server also serves the built website (with its own Content-Security-Policy). A "Live demo" landing card replaces the sign-in form.
- `Dockerfile`, `.dockerignore` and `render.yaml` for a free sample-only deployment; README has the steps.
- `scripts/bake_sample_translations.py` translates the built-in sample once with your key and saves it (`backend/app/data/sample_translations.json`); the server loads it into the translation cache at start-up, so the public sample reads in all languages without a key.
- README now has screenshots (`docs/screenshots`).
- 195 tests (7 new). The Docker image itself was not built here (no Docker service available); the same steps were run by hand and the demo server was driven in Chrome.

## 2.2.4 - small fixes after the first real runs

- "Tab- Amlodac" and "Tab-Cloff" (a dash after the form word) now show as "Amlodac" and "Cloff"; "Sy.", "Syr." and "Susp." no longer stop a brand from being recognised.
- `check_ai.py` retries a model without the thinking setting, as the app does, so models that refuse it are no longer reported as failed.
- 188 tests.

## 2.2.3 - newest models were timing out

- A real key showed models up to "gemini-3.8-flash"; the newest ones timed out (504) on a two-sentence request. Now the "no hidden thinking" setting is chosen per model family (and dropped for a model that refuses it), one model from an older generation is always among the candidates, and per-call limits are shorter (45 s reading, 20 s translation).
- `python check_ai.py` now tests every candidate model at once, shows OK/FAIL and seconds for each, and prints the exact `GEMINI_MODELS=` line to put in `.env`.
- 186 tests.

## 2.2.2 - faster, diagnosable AI calls; PDF fix

- The AI client no longer tries every "flash" model it can see. It picks up to four stable models (newest first, previews last), goes straight to the next model on a quota or permission error, remembers the model that worked, and gives translation a 25-second budget. Before, a key with no quota on some models could make an upload take minutes.
- After a total translation failure the app skips the AI for 45 seconds instead of making every page wait. A reply that is just the English sentence echoed back is no longer saved as a translation, and such entries saved by older versions are ignored.
- Errors from Google are now logged with their real reason (key removed). New `python check_ai.py` checks the key, shows the models it will use and prints a sample translation.
- PDF export: the report is laid out at a fixed desktop width and all "more" sections are opened first, so a narrow window or open DevTools no longer clips the left side or stacks lines on top of each other.
- "Sy.", "Syr.", "Susp.", "Oint." and "Drops" prefixes are dropped like "Tab." (the not-checked list also uses names as printed).
- The reading prompt now asks for handwriting, medicines marked "on"/"continue", and "1 x 5 days" style durations. Not yet tested against a real Gemini call.
- 184 tests (14 new).

## 2.2.1 - names as printed, more of the report localised

- Medicines now lead with the name written on the prescription ("Dolo 650"); the ingredient follows as "Contains: Paracetamol". Alerts, the timetable and read-aloud use the same names, and a combination's purpose is built from one sentence per ingredient.
- Test names are translated too (the name printed on the report is kept underneath).
- The toolbar buttons and the whole Reminders tab are fixed strings in all 10 languages.
- Fixed a stray ".;" in combination-medicine descriptions and a doubled strength ("Dolo 650 650 mg").
- 170 tests (12 new) and 16 browser checks (new: Hindi report shows names as printed and everything else localised).

## 2.2.0 - new look (left sidebar, summary tiles, new logo)

- Redesigned shell: dark teal left sidebar (Upload, History, Trends, Family, Account, profile chip, sign-out). On phones it becomes a slim top bar plus a bottom navigation bar.
- The report keeps its tabs (Safety alerts / Medicines / Test results / Reminders). New summary tiles above the tabs show alerts, medicines, out-of-range tests and, when present, medicines that could not be checked. Tapping a tile opens its tab.
- New logo (two overlapping circles with a plus; "mitra" means friend) in the app and the browser tab icon.
- One new UI string, `tile_unchecked`, in all 10 languages (needs native-speaker review like the rest).
- No backend logic changed. Browser end-to-end is now 15 checks.

## 2.1.0 - reminders and honesty about gaps
- Recurring **follow-up test reminders** (`POST /api/calendar/tests`): all-day events repeating every N months with an alert a week before and at 9 am; the interval is always chosen by the user.
- New **Reminders** tab (medicine alarms + test reminders).
- Medicines outside the checked list are listed in a warning box at the top of the alerts tab (`summary.unchecked`); AI-written purposes are labelled "AI description, not verified".
- 158 tests (new: month arithmetic, calendar injection, interval clamping, CSRF on the new route, unchecked list); browser end-to-end now 14 checks.

## 2.0.1 - compact layout
- Report is now tabbed (Safety alerts / Medicines / Test results) instead of one long page; the page is roughly a quarter of its former height.
- Lab results show only out-of-range values by default (one click for all); explanations sit behind a "What this can mean" toggle; normal rows stay single-line.
- Language picker is a dropdown, actions are one toolbar row, landing page is condensed.
- The PDF export still contains every tab and every test.

## 2.0.0 - from API wrapper to a usable, secure product

### What the first version was
A FastAPI + SQLite backend that sent every upload to Gemini once, cached the answer by file hash and displayed it. The deterministic interaction code existed but was never called, the interactions table was empty, alert cards were unstyled (they used Tailwind classes while Tailwind was not installed), and there was no disclaimer, no accounts, open CORS, an open history endpoint and error messages that leaked internals.

### Added
- Accounts, sessions, family profiles (sex, birth year, allergies)
- Rule engine: brand to generic (88 Indian brands), 67 drugs, 19 interaction rules, duplicate-ingredient, allergy and max-daily-dose checks
- Schedule parser (patterns, BD/TDS/QID, q8h, SOS, HS, food timing, duration) and a timetable view
- Reminders as a localized `.ics` file
- Lab engine: 37 tests with sex-specific ranges, unit conversion, report-range-first logic, `<`/`>` values, urgent flags, plain-language explanations
- Reports in 10 languages for medicines, alerts and every lab test; static UI strings offline; catalogue text translated once and cached
- Verify-and-edit screen next to the original image, with re-check
- History, trends charts, read-aloud, multi-page PDF, data export, account deletion
- Try-the-sample mode needing no account or key
- Test suite (151 tests), browser end-to-end script, bandit, pip-audit and npm audit in the workflow

### Changed
- Uploads: strict file-signature check, real-byte size limit, nothing stored but encrypted extracted rows
- AI output is treated as untrusted and validated; AI warnings are ignored in favour of computed ones
- `requirements.txt` rewritten as pinned UTF-8 (the original was UTF-16 and incomplete)
- Output token budget no longer risks truncating Indic scripts
- Frontend rewritten (still React 19 + Vite, JSX); the Vite proxy removes any hard-coded backend URL

### Rule and severity decisions (review these)
- Aspirin + warfarin, tramadol + sertraline, PDE5 inhibitor + nitrates keep their original severities.
- Paracetamol + warfarin is **moderate** (regular high-dose use matters; occasional use is usually fine).
- Aspirin + paracetamol is **low**, with rewritten text (the original overstated it).
- The original metformin + alcohol rule was dropped: alcohol is never an extracted medicine, so it could not fire.
- The two original Hindi/Marathi warnings were kept word for word.

### Removed
`ai_analyzer.py`, `database.py`, `db_models.py`, `drug_interactions.py`, `seed_db.py` (replaced by the `app/` package); `medical_processor.py` (unused OCR leftovers); the Vite/React template assets; the "Stage 8 Active" badge; the old git history was not carried over.

### Security
See [SECURITY.md](SECURITY.md). Highlights: HttpOnly SameSite=Strict cookie sessions, scrypt, lockout and rate limits, CSRF defence, encryption at rest with key rotation, security headers, production config guard, owner-scoped queries.
