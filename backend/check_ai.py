"""One-command check of the Gemini connection. Run from the backend folder:

    python check_ai.py

It sends one tiny request (a few words) to each of up to 8 candidate models at the same time,
shows which ones answer and how fast, and prints the line to put in .env for the fastest ones.
Your key is never printed.
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ThreadPoolExecutor

from app.config import get_settings
from app.services.extraction import GeminiExtractor, _brief, rank_models, thinking_for

PROMPT = 'Translate "Blood sugar two hours after a meal." into Marathi. Return ONLY a JSON array with one string.'


def probe(ex: GeminiExtractor, model: str, key: str) -> tuple[str, bool, float, str]:
    t = ex._types
    started = time.monotonic()
    think = thinking_for(t, model)
    for use_think in ((True, False) if think is not None else (False,)):
        extra = {"thinking_config": think} if use_think else {}
        try:
            resp = ex._client.models.generate_content(
                model=model, contents=[PROMPT],
                config=t.GenerateContentConfig(response_mime_type="application/json", temperature=0.0,
                                               max_output_tokens=512, http_options=t.HttpOptions(timeout=30_000), **extra))
            return model, True, time.monotonic() - started, (resp.text or "").strip().replace("\n", " ")[:80]
        except Exception as exc:  # noqa: BLE001
            # same rule as the app: a model that refuses the "no thinking" setting is retried without it
            if use_think and "thinking" in str(exc).lower():
                continue
            return model, False, time.monotonic() - started, _brief(exc, key)[:150]
    return model, False, time.monotonic() - started, "no answer"


def main() -> int:
    settings = get_settings()
    key = settings.gemini_api_key
    print("MediMitra AI check")
    print("  .env key found :", "yes (%d characters)" % len(key) if key else "NO - GEMINI_API_KEY is empty or .env is missing")
    if not key:
        print("\nPut the key after GEMINI_API_KEY= in backend/.env (no spaces, no quotes), save, and run this again.")
        return 1
    ex = GeminiExtractor(settings)
    try:
        names = [m.name.replace("models/", "") for m in ex._client.models.list()]
    except Exception as exc:  # noqa: BLE001
        print("  model list     : FAILED ->", _brief(exc, key))
        print("\nThe key was rejected or the network is blocked. Check the key in Google AI Studio.")
        return 1
    flash = [n for n in names if "flash" in n.lower()]
    print("  models visible : %d (%d flash)" % (len(names), len(flash)))
    candidates = list(settings.gemini_models) or rank_models(names, limit=8)
    print("  testing        : %s\n" % ", ".join(candidates))
    with ThreadPoolExecutor(max_workers=len(candidates) or 1) as pool:
        results = list(pool.map(lambda m: probe(ex, m, key), candidates))
    working = []
    for model, ok, secs, info in sorted(results, key=lambda r: (not r[1], r[2])):
        print("  %-4s %-34s %5.1fs  %s" % ("OK" if ok else "FAIL", model, secs, info))
        if ok:
            working.append(model)
    print()
    if not working:
        print("No model answered. The reasons above are what Google said:")
        print("  429 / RESOURCE_EXHAUSTED / limit: 0 -> free quota used up or not available for that model")
        print("  403 / PERMISSION_DENIED / API key not valid -> wrong or disabled key")
        print("  504 / timeout on every model -> network (VPN, proxy, firewall) or Google is overloaded; try later")
        return 1
    print("Add this line to backend/.env, save, and restart the backend:")
    print("  GEMINI_MODELS=" + ",".join(working[:3]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
