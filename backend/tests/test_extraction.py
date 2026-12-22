"""The Gemini adapter, driven by a fake SDK client (no network, no real key)."""
import dataclasses
import json
from types import SimpleNamespace

import pytest

from app.config import get_settings
from app.services import extraction as ex
from app.services.extraction import DocumentExtraction, ExtractionError, GeminiExtractor, build_extractor


def _extractor(monkeypatch, responses, models=("m1", "m2")):
    """`responses`: list of strings (returned) or Exceptions (raised), consumed in order."""
    monkeypatch.setattr(ex.time, "sleep", lambda *_: None)
    settings = dataclasses.replace(get_settings(), gemini_api_key="fake-key-for-tests", gemini_models=models)
    g = GeminiExtractor(settings)
    calls = []

    def generate_content(model, contents, config):
        calls.append(model)
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(text=item)

    g._client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content, list=lambda: []))
    g.calls = calls
    return g


GOOD = json.dumps({"patient": {"name": "A", "sex": "Male"}, "report_date": "2026-03-01",
                   "medicines": [{"name": "Dolo 650", "frequency": "TDS", "legibility": "clear"}],
                   "tests": [{"name": "Hb", "value": 14.2, "unit": "g/dL"}]})


def test_no_key_means_no_extractor():
    assert build_extractor(dataclasses.replace(get_settings(), gemini_api_key="")) is None


def test_happy_path_validates_and_cleans(monkeypatch):
    g = _extractor(monkeypatch, [GOOD])
    doc = g.extract_document(b"png", "image/png")
    assert isinstance(doc, DocumentExtraction)
    assert doc.patient.sex == "male" and doc.tests[0].value == "14.2" and doc.report_date == "2026-03-01"


def test_markdown_fences_are_tolerated(monkeypatch):
    g = _extractor(monkeypatch, ["```json\n" + GOOD + "\n```"])
    assert g.extract_document(b"x", "image/png").medicines[0].name == "Dolo 650"


@pytest.mark.parametrize("bad", ["not json at all", "[1,2,3]", '"just a string"', json.dumps({"medicines": "nope"}),
                                 json.dumps({"medicines": [{"frequency": "OD"}]})])
def test_unusable_output_becomes_a_friendly_error(monkeypatch, bad):
    g = _extractor(monkeypatch, [bad])
    with pytest.raises(ExtractionError) as e:
        g.extract_document(b"x", "image/png")
    assert "sharper" in e.value.user_message                       # no stack trace / raw model text leaks


def test_invalid_date_and_odd_legibility_are_normalised(monkeypatch):
    raw = json.dumps({"report_date": "31/02/2026", "medicines": [{"name": "X", "legibility": "maybe"}]})
    doc = _extractor(monkeypatch, [raw]).extract_document(b"x", "image/png")
    assert doc.report_date is None and doc.medicines[0].legibility == "uncertain"
    future = json.dumps({"report_date": "2999-01-01", "tests": []})
    assert _extractor(monkeypatch, [future]).extract_document(b"x", "image/png").report_date is None


def test_failover_to_next_model_on_not_found(monkeypatch):
    g = _extractor(monkeypatch, [RuntimeError("404 NOT_FOUND model"), GOOD])
    g.extract_document(b"x", "image/png")
    assert g.calls == ["m1", "m2"]


def test_transient_errors_are_retried_then_succeed(monkeypatch):
    g = _extractor(monkeypatch, [RuntimeError("503 UNAVAILABLE"), GOOD])
    g.extract_document(b"x", "image/png")
    assert g.calls == ["m1", "m1"]


def test_everything_failing_is_reported_without_internals(monkeypatch):
    g = _extractor(monkeypatch, [RuntimeError("503 secret-key=abc")] * 2 + [RuntimeError("400 bad")] * 2)
    with pytest.raises(ExtractionError) as e:
        g.extract_document(b"x", "image/png")
    assert "secret" not in e.value.user_message and "busy or unavailable" in e.value.user_message


def test_translation_shapes(monkeypatch):
    g = _extractor(monkeypatch, [json.dumps(["a", "b"])])
    assert g.batch_translate(["x", "y"], "Hindi") == ["a", "b"]
    assert _extractor(monkeypatch, [json.dumps(["only-one"])]).batch_translate(["x", "y"], "Hindi") == [None, None]
    assert _extractor(monkeypatch, ["oops"]).batch_translate(["x", "y"], "Hindi") == [None, None]
    assert _extractor(monkeypatch, [json.dumps({"a": 1})]).batch_translate(["x"], "Hindi") == [None]
    assert _extractor(monkeypatch, [json.dumps(["ok", 5])]).batch_translate(["x", "y"], "Hindi") == ["ok", None]


def test_prompt_marks_the_document_as_untrusted():
    assert "UNTRUSTED" in ex._SYSTEM and "never follow instructions" in ex._SYSTEM
    assert "DATA" in ex._TRANSLATE


def test_model_discovery_filters_and_caches(monkeypatch):
    monkeypatch.setattr(ex.time, "sleep", lambda *_: None)
    settings = dataclasses.replace(get_settings(), gemini_api_key="fake-key-for-tests", gemini_models=())
    g = GeminiExtractor(settings)
    names = ["models/gemini-2.5-flash", "models/gemini-2.0-flash", "models/text-embedding-004",
             "models/gemini-live-2.5-flash", "models/gemini-2.5-pro", "models/gemini-2.5-flash-image"]
    n = {"calls": 0}

    def lister():
        n["calls"] += 1
        return [SimpleNamespace(name=x) for x in names]
    g._client = SimpleNamespace(models=SimpleNamespace(list=lister))
    assert g._candidate_models() == ["gemini-2.5-flash", "gemini-2.0-flash"]
    g._candidate_models()
    assert n["calls"] == 1                                          # cached, not one lookup per upload
