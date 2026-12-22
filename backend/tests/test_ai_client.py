"""The Gemini client logic that can be checked without the network: which models are tried, how
failures are handled, that no key leaks into logs, and that English echoed back is not saved as a
translation. A fake SDK client stands in for Google."""
from types import SimpleNamespace

import pytest

from app.database import SessionLocal
from app.models import TranslationCache
from app.services import extraction as ex_mod
from app.services.extraction import ExtractionError, GeminiExtractor, _brief, rank_models, thinking_for
from app.services.translate import Translator, _key

SECRET = "AIzaSyFAKE-not-a-real-key-0123456789"


class FakeModels:
    def __init__(self, behaviour):
        self.behaviour = behaviour   # model name -> list of outcomes (exception or text), consumed in order
        self.calls: list[str] = []

    def generate_content(self, model, contents, config):
        self.calls.append(model)
        out = self.behaviour[model].pop(0)
        if isinstance(out, Exception):
            raise out
        return SimpleNamespace(text=out)


def make_extractor(behaviour, models):
    settings = SimpleNamespace(gemini_api_key=SECRET, gemini_models=tuple(models))
    ex = GeminiExtractor(settings)
    ex._client = SimpleNamespace(models=FakeModels(behaviour))
    return ex


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    slept = []
    monkeypatch.setattr(ex_mod.time, "sleep", lambda s: slept.append(s))
    return slept


def test_rank_models_prefers_stable_full_size_models_and_drops_special_ones():
    names = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3-flash-preview", "gemini-2.0-flash",
             "gemini-2.0-flash-exp", "gemini-2.5-flash-image", "gemini-2.5-flash-preview-tts",
             "gemini-flash-latest", "gemini-2.5-pro", "gemma-3-27b-it", "text-embedding-004"]
    ranked = rank_models(names)
    assert ranked[0] == "gemini-2.5-flash"
    assert ranked[1] == "gemini-2.0-flash"
    assert len(ranked) <= 4
    for bad in ("gemini-2.0-flash-exp", "gemini-2.5-flash-image", "gemini-2.5-flash-preview-tts",
                "gemini-2.5-pro", "gemma-3-27b-it", "text-embedding-004"):
        assert bad not in ranked
    assert rank_models([]) == []


def test_quota_error_goes_straight_to_the_next_model_without_waiting(no_sleep):
    quota = RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded, limit: 0")
    ex = make_extractor({"a": [quota], "b": ["[1]"]}, ["a", "b"])
    assert ex._generate(["x"], 100) == "[1]"
    assert ex._client.models.calls == ["a", "b"]
    assert no_sleep == []


def test_momentary_overload_is_retried_once_on_the_same_model(no_sleep):
    ex = make_extractor({"a": [RuntimeError("503 UNAVAILABLE high demand"), "ok"]}, ["a"])
    assert ex._generate(["x"], 100) == "ok"
    assert ex._client.models.calls == ["a", "a"]
    assert no_sleep == [1.5]


def test_the_model_that_worked_is_tried_first_next_time():
    ex = make_extractor({"a": [RuntimeError("404 not found"), "x"], "b": ["one", "two"]}, ["a", "b"])
    ex._generate(["q"], 10)
    ex._generate(["q"], 10)
    assert ex._client.models.calls == ["a", "b", "b"]   # second request never touches the broken model


def test_all_models_failing_raises_a_safe_message_and_keeps_the_key_out_of_the_reason():
    err = RuntimeError(f"403 PERMISSION_DENIED API key not valid: {SECRET}")
    ex = make_extractor({"a": [err], "b": [err]}, ["a", "b"])
    with pytest.raises(ExtractionError) as info:
        ex._generate(["x"], 10)
    assert SECRET not in str(info.value)
    assert SECRET not in ex.last_error and "PERMISSION_DENIED" in ex.last_error


def test_brief_scrubs_keys_and_truncates():
    text = _brief(RuntimeError("bad " + SECRET + " " + "z" * 1000), SECRET)
    assert SECRET not in text and len(text) < 260
    assert "AIzaSyABCDEFGHIJKLMNOP" not in _brief(RuntimeError("k=AIzaSyABCDEFGHIJKLMNOP"))


def test_time_budget_stops_trying_more_models(monkeypatch):
    ex = make_extractor({"a": [RuntimeError("404")], "b": ["late"]}, ["a", "b"])
    clock = iter([0.0, 0.0, 99.0, 99.0, 99.0])
    monkeypatch.setattr(ex_mod.time, "monotonic", lambda: next(clock))
    with pytest.raises(ExtractionError):
        ex._generate(["x"], 10, budget_s=25.0)
    assert ex._client.models.calls == ["a"]


# ------------------------------------------------------------------ translator guards
class Provider:
    def __init__(self, mode):
        self.mode, self.calls = mode, 0

    def batch_translate(self, texts, language):
        self.calls += 1
        if self.mode == "down":
            raise ExtractionError("down")
        if self.mode == "echo":
            return list(texts)               # model ignored the instruction and returned English
        return [f"[{language}] {t}" for t in texts]


SENTENCE = "Blood sugar two hours after a meal."


def test_english_echoed_back_is_not_saved_as_a_translation():
    p = Provider("echo")
    with SessionLocal() as db:
        out, meta = Translator(p).translate(db, [SENTENCE], "Marathi")
        assert out[SENTENCE] == SENTENCE and meta["missing"] == 1 and meta["translated"] == 0
        assert db.query(TranslationCache).count() == 0


def test_bad_entries_saved_by_older_versions_are_ignored_and_replaced():
    p = Provider("ok")
    with SessionLocal() as db:
        db.add(TranslationCache(key=_key("Marathi", SENTENCE), language="Marathi",
                                source_text=SENTENCE, translated=SENTENCE))
        db.commit()
        out, meta = Translator(p).translate(db, [SENTENCE], "Marathi")
        assert out[SENTENCE] == f"[Marathi] {SENTENCE}" and meta["missing"] == 0
        assert p.calls == 1


def test_short_names_and_abbreviations_may_stay_unchanged():
    class Same:
        def batch_translate(self, texts, language):
            return list(texts)
    with SessionLocal() as db:
        out, meta = Translator(Same()).translate(db, ["HbA1c"], "Hindi")
        assert meta["missing"] == 0 and out["HbA1c"] == "HbA1c"


def test_after_a_total_failure_the_ai_is_skipped_for_a_short_while():
    p = Provider("down")
    tr = Translator(p)
    with SessionLocal() as db:
        _, m1 = tr.translate(db, [SENTENCE], "Marathi")
        _, m2 = tr.translate(db, ["Used to treat high blood pressure."], "Marathi")
    assert p.calls == 1                      # the second page did not wait for another failure
    assert m1["missing"] == 1 and m2["missing"] == 1


def test_newest_models_are_not_the_only_candidates():
    names = ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-2.5-flash"]
    assert rank_models(names) == ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-2.5-flash", "gemini-3.6-flash"]


def test_thinking_is_switched_off_per_model_family_and_dropped_if_a_model_refuses_it():
    from google.genai import types
    assert thinking_for(types, "gemini-2.5-flash").thinking_budget == 0
    assert thinking_for(types, "gemini-3.8-flash").thinking_level == types.ThinkingLevel.MINIMAL
    assert thinking_for(types, "gemini-2.0-flash") is None and thinking_for(types, "gemini-flash-latest") is None

    class Rec(FakeModels):
        def generate_content(self, model, contents, config):
            self.calls.append((model, config.thinking_config is not None))
            if config.thinking_config is not None:
                raise RuntimeError("400 INVALID_ARGUMENT: thinking level is not supported for this model")
            return SimpleNamespace(text="fine")
    ex = make_extractor({}, ["gemini-3.8-flash"])
    ex._client = SimpleNamespace(models=Rec({}))
    assert ex._generate(["x"], 10) == "fine"
    assert ex._client.models.calls == [("gemini-3.8-flash", True), ("gemini-3.8-flash", False)]
    assert ex._generate(["x"], 10) == "fine"          # remembered: no wasted first try next time
    assert ex._client.models.calls[-1] == ("gemini-3.8-flash", False)
