# BFH-Entscheidungen – Automatisierte Zusammenfassungen & Wochenbericht (PDF)

Dieses Projekt ruft wöchentlich die neuesten Entscheidungen des **Bundesfinanzhofs (BFH)** ab, extrahiert den Text und erzeugt **narrative Kurzfassungen** über die OpenAI-API.  
Zum Schluss werden alle Entscheidungen der Woche in einem **formalen Wochen-PDF** (Titelseite inkl. Kalenderwoche/Jahr, Aktenzeichen je Fall, technischer Hinweisblock mit Modellname & API-Kosten) zusammengeführt.  
Das Wochen-PDF wird **automatisch per E-Mail** versendet (SMTP).

---

## ✨ Features
- Abruf der neuesten BFH-Entscheidungen via RSS
- Textextraktion von der Detailseite des BFH (Leitsätze und Volltext)
- Narrative Zusammenfassung per OpenAI-API (ein Absatz, höchstens 5 Sätze)
  - Standardmodell `gpt-5.4-nano`, wählbar über das Secret `MODEL`
  - Liefert das Modell keine Antwort, werden nacheinander `gpt-5.4-mini` und `gpt-5.4` versucht
- Wöchentliches PDF mit Titelseite (formal), je Entscheidung Aktenzeichen, Thema, Art, Datum und Senat
- „Technische Hinweise“: tatsächlich verwendete Modelle + angefallene API-Kosten
- **Mailversand** des Wochen-PDFs aus GitHub Actions

## ⚠️ Fehlerfälle
- **OpenAI-Guthaben aufgebraucht oder API-Schlüssel ungültig:** Es werden keine weiteren API-Aufrufe gemacht. Der Bericht wird mit den Leitsätzen und einem deutlichen Hinweis trotzdem verschickt, der Betreff der Mail enthält „ACHTUNG“ und der Workflow wird rot.
- **Volltext einer Entscheidung nicht abrufbar:** Die Entscheidung erscheint mit Link und Hinweis im Bericht, die übrigen werden normal verarbeitet.

## 🔬 Modellvergleich
Der Workflow **Modellvergleich** (nur manuell unter *Actions → Modellvergleich → Run workflow*) fasst die neuesten Entscheidungen mit mehreren Anbietern zusammen:
- OpenAI `gpt-5.4-nano` (Secret `OPENAI_API_KEY`)
- Anthropic Claude Haiku 5.5 (Secret `ANTHROPIC_API_KEY`)
- Mistral Small 4 (Secret `MISTRAL_API_KEY`)

Anbieter ohne Secret werden übersprungen. Das Ergebnis steht mit Leitsatz zum Abgleich, Kosten und Dauer direkt auf der Seite des Workflow-Laufs und zusätzlich als Download (*modellvergleich*). Der Wochenbericht bleibt davon unberührt.

## 🧪 Tests
```
pip install -r requirements.txt
python tests/test_fetch_bfh.py
python tests/test_generate_weekly_report.py
python tests/test_compare_models.py
```
Die Tests laufen ohne Netzwerk und ohne API-Schlüssel und werden bei jedem Push in GitHub Actions ausgeführt.
