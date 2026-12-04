"""Tests für compare_models.py – ohne Netzwerk und ohne API-Schlüssel."""
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import compare_models as cm  # noqa: E402

E = types.SimpleNamespace


def fake_ok(text):
    return {"model": "fake-1", "text": "Kurzfassung.", "note": "", "tokens": (10_000, 200), "cost": 0.0021}


def fake_fail(text):
    raise RuntimeError("Serverfehler")


def fake_skip(text):
    raise cm.Skipped("KEY fehlt")


def test_report():
    entries = [E(title="II B 87/25", link=f"https://example.org/{i}", get=lambda k, d="": d) for i in range(2)]
    cm.feedparser.parse = lambda url: E(entries=entries)

    def fetch(url):
        if url.endswith("/1"):
            raise RuntimeError("404")
        return {"text": "Volltext II B 87/25", "leitsatz": "Ein Leitsatz.", "topic": "Thema", "decision": ""}
    cm.fb.fetch_decision = fetch
    cm.PROVIDERS = {"A": fake_ok, "B": fake_fail, "C": fake_skip}

    with tempfile.TemporaryDirectory() as d:
        cwd = os.getcwd()
        os.chdir(d)
        os.environ.pop("GITHUB_STEP_SUMMARY", None)
        try:
            cm.main()
            files = os.listdir("vergleich")
            text = open(os.path.join("vergleich", files[0]), encoding="utf-8").read()
        finally:
            os.chdir(cwd)

    assert "| A | 1 | 0 | 0,0021 USD |" in text
    assert "| B | 0 | 1 |" in text
    assert "übersprungen (KEY fehlt)" in text
    assert "II B 87/25: Thema" in text and "> Ein Leitsatz." in text
    assert "Volltext konnte nicht geladen werden" in text
    assert "Fehler: `RuntimeError: Serverfehler`" in text
    print("✅ test_report")


def test_mistral_parsing():
    os.environ["MISTRAL_API_KEY"] = "dummy"
    payload = {
        "model": "mistral-small-2603",
        "choices": [{"finish_reason": "stop", "message": {"content": [
            {"type": "thinking", "thinking": [{"type": "text", "text": "intern"}]},
            {"type": "text", "text": "Zusammenfassung."},
        ]}}],
        "usage": {"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000},
    }
    cm.requests.post = lambda *a, **k: E(raise_for_status=lambda: None, json=lambda: payload)
    r = cm.summarize_mistral("Text")
    assert r["text"] == "Zusammenfassung." and r["model"] == "mistral-small-2603"
    assert abs(r["cost"] - 0.75) < 1e-9
    print("✅ test_mistral_parsing")


def test_missing_keys():
    for var in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "MISTRAL_API_KEY"):
        os.environ.pop(var, None)
    for func in (cm.summarize_openai, cm.summarize_anthropic, cm.summarize_mistral):
        r = cm.run_provider("x", func, "Text")
        assert "skipped" in r, r
    print("✅ test_missing_keys")


if __name__ == "__main__":
    test_mistral_parsing()
    test_missing_keys()
    test_report()
    print("✅ Alle Vergleichstests erfolgreich.")
