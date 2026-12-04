"""
Modellvergleich: fasst dieselben BFH-Entscheidungen mit mehreren Anbietern zusammen
und schreibt die Ergebnisse nebeneinander in einen Markdown-Bericht.

Läuft unabhängig vom Wochenbericht (eigener Workflow, nur manuell startbar).
Anbieter ohne API-Schlüssel werden übersprungen.
"""
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import feedparser
import requests
from bs4 import BeautifulSoup

import fetch_bfh as fb

MAX_TOKENS = 4000

# Preise pro 1M Tokens (USD) – Stand November 2026
PRICES = {
    "gpt-5.4-nano": {"input": 0.20, "output": 1.25},
    # Claude Haiku 5.5: bis 100.000 Input-Tokens pro Anfrage, darüber 0,50 / 2,50
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50},
    "claude-haiku-5-5 (>100K)": {"input": 0.50, "output": 2.50},
    "mistral-small": {"input": 0.15, "output": 0.60},
}


class Skipped(Exception):
    """Anbieter nicht konfiguriert (kein API-Schlüssel)."""


def cost(price_key: str, tin: int, tout: int) -> float:
    p = PRICES[price_key]
    return tin * p["input"] / 1_000_000 + tout * p["output"] / 1_000_000


def summarize_openai(text: str) -> dict:
    if not os.getenv("OPENAI_API_KEY"):
        raise Skipped("OPENAI_API_KEY fehlt")
    model = "gpt-5.4-nano"
    r = fb.get_client().chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": fb.SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        reasoning_effort="low",
        max_completion_tokens=MAX_TOKENS,
    )
    tin, tout = r.usage.prompt_tokens or 0, r.usage.completion_tokens or 0
    return {
        "model": model,
        "text": (r.choices[0].message.content or "").strip(),
        "note": "abgeschnitten" if r.choices[0].finish_reason == "length" else "",
        "tokens": (tin, tout),
        "cost": cost(model, tin, tout),
    }


_anthropic_client = None

def summarize_anthropic(text: str) -> dict:
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise Skipped("ANTHROPIC_API_KEY fehlt")
    import anthropic  # nur für den Vergleich nötig

    global _anthropic_client
    if _anthropic_client is None:
        _anthropic_client = anthropic.Anthropic(max_retries=4, timeout=300)
    model = "claude-haiku-5-5"
    r = _anthropic_client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system=fb.SYSTEM_PROMPT,
        output_config={"effort": "low"},  # entspricht reasoning_effort="low" bei OpenAI
        messages=[{"role": "user", "content": text}],
    )
    tin, tout = r.usage.input_tokens or 0, r.usage.output_tokens or 0
    note = {"max_tokens": "abgeschnitten", "refusal": "abgelehnt"}.get(r.stop_reason, "")
    price_key = model if tin <= 100_000 else f"{model} (>100K)"
    return {
        "model": model,
        "text": "\n".join(b.text for b in r.content if b.type == "text").strip(),
        "note": note,
        "tokens": (tin, tout),
        "cost": cost(price_key, tin, tout),
    }


def summarize_mistral(text: str) -> dict:
    key = os.getenv("MISTRAL_API_KEY")
    if not key:
        raise Skipped("MISTRAL_API_KEY fehlt")
    resp = requests.post(
        "https://api.mistral.ai/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={
            "model": "mistral-small-latest",
            "messages": [
                {"role": "system", "content": fb.SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ],
            "max_tokens": MAX_TOKENS,
        },
        timeout=300,
    )
    resp.raise_for_status()
    data = resp.json()
    choice = data["choices"][0]
    content = choice["message"].get("content") or ""
    if isinstance(content, list):  # Antwort in Teilen, z. B. mit Denkschritten
        content = "".join(c.get("text", "") for c in content if c.get("type") == "text")
    usage = data.get("usage") or {}
    tin, tout = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
    return {
        "model": data.get("model", "mistral-small-latest"),
        "text": content.strip(),
        "note": "abgeschnitten" if choice.get("finish_reason") == "length" else "",
        "tokens": (tin, tout),
        "cost": cost("mistral-small", tin, tout),
    }


PROVIDERS = {
    "OpenAI GPT-5.4 nano": summarize_openai,
    "Anthropic Claude Haiku 5.5": summarize_anthropic,
    "Mistral Small 4": summarize_mistral,
}


def run_provider(name: str, func, text: str) -> dict:
    start = time.monotonic()
    try:
        result = func(text)
    except Skipped as e:
        return {"name": name, "skipped": str(e)}
    except Exception as e:
        print(f"⚠️ {name}: {e}")
        return {"name": name, "error": f"{type(e).__name__}: {e}"}
    result["name"] = name
    result["seconds"] = time.monotonic() - start
    print(f"✅ {name}: {result['tokens'][0]} + {result['tokens'][1]} Tokens, {result['seconds']:.1f} s")
    return result


def fmt_usd(v: float) -> str:
    return f"{v:.4f} USD".replace(".", ",")


def build_report(cases: list[dict]) -> str:
    now = datetime.now(ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y, %H:%M Uhr")
    lines = [f"# Modellvergleich BFH-Zusammenfassungen", "", f"Erstellt am {now}.", ""]

    # Gesamtübersicht
    totals = {}
    for case in cases:
        for r in case["results"]:
            t = totals.setdefault(r["name"], {"ok": 0, "fail": 0, "skipped": None, "cost": 0.0, "seconds": 0.0, "out": 0})
            if "skipped" in r:
                t["skipped"] = r["skipped"]
            elif "error" in r:
                t["fail"] += 1
            else:
                t["ok"] += 1
                t["cost"] += r["cost"]
                t["seconds"] += r["seconds"]
                t["out"] += r["tokens"][1]
    lines += ["| Modell | Erfolgreich | Fehler | Kosten gesamt | Ø Dauer | Ø Output-Tokens |",
              "|---|---|---|---|---|---|"]
    for name, t in totals.items():
        if t["skipped"]:
            lines.append(f"| {name} | – | – | übersprungen ({t['skipped']}) | – | – |")
            continue
        avg = lambda v: v / t["ok"] if t["ok"] else 0
        lines.append(f"| {name} | {t['ok']} | {t['fail']} | {fmt_usd(t['cost'])} | "
                     f"{avg(t['seconds']):.1f} s | {avg(t['out']):.0f} |")
    lines.append("")

    for i, case in enumerate(cases, 1):
        lines += ["---", "", f"## {i}. {case['title']}", "", f"[Entscheidung beim BFH]({case['link']})", ""]
        if case.get("error"):
            lines += [f"⚠️ {case['error']}", ""]
            continue
        if case.get("leitsatz"):
            lines += ["**Leitsatz (zum Abgleich):**", ""]
            lines += [f"> {l}" for l in case["leitsatz"].splitlines() if l.strip()]
            lines.append("")
        for r in case["results"]:
            lines.append(f"### {r['name']}")
            lines.append("")
            if "skipped" in r:
                lines += [f"_Übersprungen: {r['skipped']}_", ""]
            elif "error" in r:
                lines += [f"⚠️ Fehler: `{r['error']}`", ""]
            else:
                tin, tout = r["tokens"]
                meta = f"_{r['model']} · {tin} + {tout} Tokens · {fmt_usd(r['cost'])} · {r['seconds']:.1f} s"
                meta += f" · {r['note']}_" if r["note"] else "_"
                lines += [r["text"] or "_(leere Antwort)_", "", meta, ""]
    return "\n".join(lines)


def main():
    count = int(os.getenv("COMPARE_COUNT") or 3)
    feed = feedparser.parse("https://www.bundesfinanzhof.de/de/precedent.rss")
    cases = []

    for entry in feed.entries[:count]:
        topic = fb.clean_text(BeautifulSoup(entry.get("summary", ""), "html.parser").get_text(" "))
        case = {"title": entry.title, "link": entry.link, "leitsatz": "", "results": []}
        cases.append(case)
        print(f"\n📄 {entry.title}")
        try:
            decision = fb.fetch_decision(entry.link)
        except Exception as e:
            case["error"] = f"Volltext konnte nicht geladen werden: {e}"
            continue
        title = fb.title_with_case_number(entry.title, decision["text"])
        topic = topic or decision["topic"]
        case["title"] = f"{title}: {topic}" if topic and topic not in title else title
        case["leitsatz"] = decision["leitsatz"]
        text = decision["text"][:fb.MAX_INPUT_CHARS]
        case["results"] = [run_provider(name, func, text) for name, func in PROVIDERS.items()]

    report = build_report(cases)
    os.makedirs("vergleich", exist_ok=True)
    filename = f"vergleich/Modellvergleich_{datetime.now(ZoneInfo('Europe/Berlin')):%Y-%m-%d_%H%M}.md"
    with open(filename, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"\n📝 Bericht geschrieben: {filename}")

    # Direkt auf der Seite des Workflow-Laufs anzeigen
    summary_file = os.getenv("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as f:
            f.write(report + "\n")


if __name__ == "__main__":
    main()
