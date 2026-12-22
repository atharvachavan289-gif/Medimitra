# MediMitra

Turn a photo of a prescription or lab report into a **checked, plain-language, multilingual summary**: what to take and when, which medicines clash, and what each lab value means. Available in English, Hindi, Marathi, Gujarati, Bengali, Tamil, Telugu, Kannada, Malayalam and Punjabi.

> Information only. MediMitra is not medical advice and can make mistakes. Always confirm with a doctor or pharmacist.
>
**Live demo:** https://medimitra-demo.onrender.com (sample-only; free hosting, so the first load can take about a minute)

## Screenshots

| | |
|---|---|
| ![Landing page of the sample-only demo](docs/screenshots/1-landing.png) | ![Safety alerts tab: critical and high alerts with what to do](docs/screenshots/2-safety-alerts.png) |
| ![Medicines tab: timetable plus names as printed](docs/screenshots/3-medicines.png) | ![Test results tab with range bars and explanations](docs/screenshots/4-test-results.png) |
| ![Reminders tab: medicine alarms and recurring test reminders](docs/screenshots/5-reminders.png) | <img src="docs/screenshots/6-phone.png" alt="Phone view with bottom navigation" width="260"> |

Screenshots are of the built-in sample in English; the same report switches between 10 languages.

## Why this is not "an AI wrapper"

AI does exactly two jobs: **read** a photo/PDF into rows, and **translate** short catalogue sentences. Everything that decides what you are told is ordinary, tested code.

| Decision | Done by | Where |
|---|---|---|
| Brand name to generic (Dolo, Ecosprin, Warf ...) | lookup table + fuzzy match, flagged when approximate | `backend/app/services/drugs.py` |
| Drug-drug interactions, duplicate ingredients, allergies, max daily dose | rule engine (19 rules, 67 drugs, 88 Indian brands) | `drugs.py`, `app/data/drugs_data.py` |
| Dose schedule ("1-0-1", "BD", "q8h", "SOS", "HS") | parser to structured slots | `services/schedule.py` |
| Lab unit conversion, range classification, urgent flags | 37-test catalogue, sex-specific ranges, qualifiers (`<`, `>`) | `services/labs.py`, `app/data/labs_data.py` |
| Calendar reminders | RFC 5545 `.ics` generator | `services/ics.py` |
| Reading the photo; translating catalogue text | Gemini (untrusted output, validated, length-capped) | `services/extraction.py`, `translate.py` |

AI-supplied warnings are **discarded**; the app computes its own. Analysis is recomputed every time a record is opened, so improved rules and a newly added allergy apply to old records. Switching language never needs a re-upload.

## Features

- Upload photo/PDF, then **check and correct what was read** beside your original; the checks re-run on your corrections
- Safety alerts with severity, plain-language reason and what to do
- Medicine timetable (morning / afternoon / evening / night, with food timing) and a localized **medicine alarms file (.ics)** for Google, Apple or Outlook calendars
- **Follow-up test reminders**: tick a test, choose how often, get a recurring calendar alert a week before and on the day. The *person or their doctor* chooses the interval; the app never decides how often a test is needed
- **Honest about gaps**: a medicine outside the checked list is called out at the top of the alerts tab ("could NOT be safety-checked"), and any AI-written description is labelled as unverified
- Lab reports in all 10 languages: status, expected range, what each test measures and what a low/high value can mean; mixed units (mmol/L vs mg/dL, lakhs/cumm) are normalised
- **Trends**: each test over time with the expected range as a band
- Family profiles (sex, birth year, allergies)
- Read-aloud in the chosen language (uses voices installed on your device)
- Multi-page PDF export; export all your data as JSON; delete your account and everything in it
- Works with no AI key: sample report, all checks, schedules, reminders. Without a key, explanations and test names appear in English (the report says so); with a key, Gemini translates them on first use and the result is cached, so each sentence is translated once
- Medicine names are shown exactly as printed on the prescription ("Dolo 650"), with the ingredient on a second line ("Contains: Paracetamol")

## Run it (Windows PowerShell, macOS and Linux)

Requires Python 3.11+ and Node 20+.

```powershell
# 1. Backend
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env               # macOS/Linux: cp .env.example .env
# put your own key after GEMINI_API_KEY= in backend/.env (needed to read photos and to translate explanations; the sample works without it)
python check_ai.py                  # optional: tests each candidate model, shows which answer and how fast, and prints the GEMINI_MODELS line to use (never prints the key)
python main.py                       # API on http://127.0.0.1:8000  (docs at /api/docs in development)

# 2. Frontend (second terminal)
cd frontend
npm ci
npm run dev                          # http://localhost:5173
```

Open http://localhost:5173 and press **Try the sample**. In development, secrets are generated for you into `backend/data/.dev_secrets.json` (git-ignored).

## Live demo (sample-only, free to host)

A public copy can run **sample-only**: `DEMO_MODE=true` switches off sign-up, uploads and the AI key (it ignores `GEMINI_API_KEY`), uses throw-away secrets and serves the website and API from one container. Nothing personal is ever collected, and no quota can be spent.

1. **Once, on your own computer**, translate the sample so it reads well in all 10 languages without any key on the server:
   `cd backend` then `python scripts\bake_sample_translations.py` (needs your working key in `backend/.env`; try `python check_ai.py` first). Commit the file it writes, `backend/app/data/sample_translations.json`. Have someone who reads these languages review it before calling it verified.
2. Push the repo to GitHub.
3. On [render.com](https://render.com): **New, Blueprint**, choose the repo, **Apply**. `render.yaml` and the `Dockerfile` do the rest; no environment values need to be entered.
4. Open `https://<your-service>.onrender.com/api/health` (should show `{"status":"ok"}`), then the main page and **Try the sample**. Put the link at the top of this README and in the repo's **About, Website** box.

Free web services on Render go to sleep after about 15 minutes without visitors, so the first visit after a quiet period can take about a minute; this is how that plan works, not a fault. To try the container on your own machine: `docker build -t medimitra-demo .` then `docker run -p 8000:8000 medimitra-demo`.

## Tests

```powershell
cd backend
pip install -r requirements-dev.txt
pytest --cov=app                     # 195 tests, ~96% coverage
bandit -r app                        # static security scan
pip-audit -r requirements.txt        # dependency CVEs
cd ../frontend; npm run lint; npm audit
```

Tests never call Gemini: they use a stand-in reader and a fake key.

Browser end-to-end (Playwright + Chrome, no AI key needed; 16 checks):

```powershell
cd backend ; $env:GEMINI_API_KEY="fake-key-for-tests" ; python -m tests.e2e_server     # terminal 1
cd frontend ; npm run dev                                                              # terminal 2
pip install playwright ; python e2e/smoke.py                                           # terminal 3
```

## Security at a glance

Details and residual risks are in [SECURITY.md](SECURITY.md).

- scrypt password hashing; JWT in an **HttpOnly, SameSite=Strict** cookie (no tokens in JavaScript-readable storage); logout-everywhere revokes tokens
- Account lockout, per-IP and per-account rate limits, generic login errors, timing equalised for unknown users
- Profile data and record contents **encrypted at rest** (Fernet, key rotation supported); uploaded files and file names are never stored
- CSRF defence (custom header + Origin check), explicit CORS list, strict security headers and CSP, `no-store` on API responses
- Upload type decided by file signature, not name; request size enforced on actual bytes
- Other people's record ids return 404; validation errors never echo input; server errors are generic with a request id
- Production refuses to start with weak or missing secrets, insecure cookies or http origins
- 0 known vulnerabilities in Python and npm dependencies; bandit clean

## Project layout

```
backend/app/        config, security, models, routers (auth, profiles, records)
backend/app/services/  drugs, labs, schedule, ics, extraction (AI), translate, analysis
backend/app/data/   drug and lab knowledge (plain Python data)
backend/tests/      195 tests incl. security, IDOR, JWT forgery, encryption-at-rest, mutation-checked
frontend/src/       React 19 + Vite; i18n/strings.json holds all 10 languages
e2e/smoke.py        browser end-to-end check
```

## Roadmap (not built)

- Push-style reminders beyond a calendar: WhatsApp (Business Cloud API, approved templates, explicit opt-in, per-message cost), SMS (India DLT registration), or web push. These need a stored phone number and a scheduler, which changes the privacy model, so they will be opt-in and encrypted.
- Import a larger vetted drug list and interaction source, with pharmacist review of the rules and wording.
- Native-speaker review of the Indian-language text; Redis-backed rate limiting; email verification and password reset.

See [CHANGELOG.md](CHANGELOG.md) for what changed from the first version and [LIMITATIONS.md](LIMITATIONS.md) for what is deliberately not done.
