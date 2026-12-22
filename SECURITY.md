# Security

MediMitra handles health information, so security is part of the design, not an add-on. This document lists the threats considered, the controls in the code, and the risks that remain.

## Assets

Health data (medicines, lab values, allergies), account credentials, the AI API key, encryption keys.

## Threats and controls

| Threat | Control | Test |
|---|---|---|
| Stolen password database | scrypt (N=32768, r=8, p=3), per-hash salt and parameters; policy: 10+ characters, letters mixed with numbers or symbols, not a common password, not containing the email name | `test_security.py` primitives |
| Credential stuffing / brute force | 5 failures lock the account 15 min; per-IP and per-account limits; identical 401 for wrong password and unknown user; dummy hash equalises timing | lockout, rate-limit tests |
| Session theft by XSS | token only in an HttpOnly, SameSite=Strict cookie; no secrets in localStorage; CSP `default-src 'none'` on API; React escapes output | e2e checks cookie flags and web storage |
| CSRF | state-changing `/api` calls need `X-Requested-With: MediMitra` plus an allowed Origin; SameSite=Strict; explicit CORS origins (never `*`) | CSRF and CORS tests |
| Forged or replayed tokens | HS256 with required iss, aud, exp, iat, sub; `alg:none` and wrong-key tokens rejected; `token_version` makes logout-everywhere revoke every older token | forged/expired/alg-none tests |
| Reading another user's data (IDOR) | every lookup is scoped to the signed-in user; foreign ids return 404 (not 403, so existence is not leaked) | two-user IDOR tests |
| Database file stolen or leaked | profile and record payloads Fernet-encrypted; keys are in the environment, not the database; MultiFernet key rotation; no plaintext found in a raw DB dump | `no plaintext in the DB dump` test |
| Duplicate-file fingerprinting | de-duplication uses an HMAC keyed per user and profile, not a plain hash | tests |
| Malicious upload | type from magic bytes (PDF/PNG/JPEG/WebP), not Content-Type or name; size counted on real bytes by a pure-ASGI middleware (413); file bytes and names never stored | upload and middleware tests |
| Prompt injection via the document | the reader prompt marks the document as untrusted data; output must parse into strict pydantic models; text is sanitised and length-capped; AI warnings are ignored and safety checks are code | extraction tests |
| ICS/calendar injection | RFC 5545 escaping and line folding; injected `BEGIN:`/`ATTENDEE` cannot start a property | ICS test |
| Information leakage | validation errors do not echo input; 500s return a generic message plus request id; logs omit query strings and health data; IPs in the audit log are truncated | tests |
| Unsafe deployment | in production the app refuses to start with a short JWT secret, no encryption key, insecure cookies, `*` or http origins; API docs are disabled | config tests |
| Abuse of the AI key | uploads need an account, are rate-limited per minute and per day, and size-capped | rate-limit tests |
| Data subject rights | `GET /api/account/export` (everything, decrypted) and `DELETE /api/account` (cascade, password required) | account tests |

## Verification performed

- 195 automated tests, ~96% line coverage.
- Mutation check: 12 security controls were deliberately broken one at a time (ownership checks, CSRF, encryption, token revocation, upload sniffing, JWT audience, lockout, ICS escaping, rate limiter, streaming size limit, password comparison); the suite failed for every one.
- `bandit -r app`: no issues. `pip-audit`: no known vulnerabilities. `npm audit`: 0 vulnerabilities.
- Browser end-to-end in Chrome against the real backend, including cookie flags and web-storage inspection.

## Residual risks (be honest about these)

- **Rate limiting is in-process memory.** With several workers or servers, each has its own counters. Use a shared store (Redis) before scaling out.
- **Keys live in environment variables.** A host compromise exposes them. Use a secret manager in production.
- **Encryption is application-level on SQLite.** Metadata such as record timestamps and row counts is not encrypted. Use disk encryption and backups on the host.
- **No email verification or password reset yet**, so a forgotten password means a lost account.
- **No TLS in the repo.** Run behind HTTPS (reverse proxy) and set `COOKIE_SECURE=true`; production mode enforces it.
- **The AI provider sees the uploaded image** while it is being read. Do not upload documents you are not willing to send to that provider.
- **No third-party penetration test** has been done.

## Reporting a problem

Open a private security advisory on the repository or contact the maintainer directly. Please do not post details in a public issue.

## Public demo mode

`DEMO_MODE=true` is meant for a public, sample-only copy: registration is closed, `GEMINI_API_KEY` is ignored, upload and account routes cannot be used (there are no accounts), and the secrets are random values created at start-up and never stored. When the server also serves the website it adds a strict Content-Security-Policy (`default-src 'self'`, no inline scripts) and refuses paths outside the website folder.
