# Known limitations

Written so nobody is surprised. None of these are hidden by the app; most are flagged in the UI.

## Where the medical content comes from
- The drug purposes, interaction rules and wording, lab ranges and test explanations are **hand-written reference data** in `backend/app/data/` (`drugs_data.py`, `labs_data.py`). They were compiled by the AI assistant that built this project from widely published labelling and general adult reference intervals. They are **not pulled live from an authoritative database** (such as a national formulary or a lab-standards body) and have **not been reviewed by a pharmacist or doctor**. Treat them as a draft for professional review; the files are plain data so a reviewer can read and correct them.
- Non-English versions of this catalogue text are produced by Gemini the first time they are needed and then cached; only two warnings ship with fixed Hindi/Marathi wording. With no AI key, those texts and the names of lab tests fall back to English (the report says so). The labels, status words, schedule words, notes, toolbar and reminder-tab text and the disclaimer are fixed strings and always work offline. Gemini translation has not been run live in this project's tests (a stand-in is used), so the first real run with a key should be checked by someone who reads the language.

## Medical scope
- **Not medical advice and not a medical device.** It helps people understand documents; it does not diagnose or prescribe.
- The knowledge base is deliberately small and curated (67 drugs, 19 interaction rules, 37 lab tests). A medicine or test that is not in it is flagged "not in our list", never guessed. "No clash found" means none in *our* rules.
- Lab ranges are for **adults**. Children (under 18) get no built-in classification, only the range printed on the report. Pregnancy and age-specific ranges are not modelled. If sex is not set, a wider range is used and the report says so.
- Maximum daily dose is checked for single-ingredient adult prescriptions; ingredients inside combination tablets are not summed across products.
- Dose schedules the parser cannot understand are shown as "not understood, ask your doctor" and are excluded from reminders.

## Language
- UI chrome (sign-in, profile forms, buttons outside the report) is English. The report itself, alerts, schedules, lab results, explanations, notes and the disclaimer are localized.
- Test and medicine names stay as printed/English.
- **The Indian-language strings were written by an AI and have not been reviewed by native speakers or a clinician.** Have them reviewed before real-world use. AI-translated catalogue text is cached and shared, so one bad translation would repeat.
- Read-aloud uses voices installed on the device; some devices have no voice for some languages (the app tells the user).

## Engineering
- Rate limiting is in memory (single process). Use Redis for several workers.
- SQLite only; no migrations tool yet. The original `medimitra.db` is not migrated.
- Reminders are `.ics` calendar files, not push, WhatsApp or SMS notifications. The phone's calendar app raises the alert; the app does not know whether a dose was taken. Whether an alarm sounds loudly depends on the calendar app's notification settings.
- Test-reminder intervals are chosen by the user; the app does not know which tests a condition needs or how often.
- No email verification or password reset.
- Reading photos needs an external AI service and an API key; quality depends on the photo. The verify screen exists because reading is imperfect.
- Docker/nginx/HTTPS deployment files are not included.

## What was not tested
- Live calls to Gemini (tests use a stand-in so no key is ever used or needed). `python check_ai.py` is the way to test your own key.
- Browsers other than Chrome; real mobile devices (a 390 px viewport was checked).
- Production HTTPS deployment.

## Demo deployment

- The Docker image and the Render setup have not been run from this development environment; follow the README steps and check `/api/health` after deploying.
- On a free host the demo sleeps when idle and its disk is wiped on restart (nothing needs to persist in demo mode).
- Until `bake_sample_translations.py` has been run, the public sample shows English explanations in other languages (with a "partly translated" notice). The baked translations are machine-made and need review by native speakers.
