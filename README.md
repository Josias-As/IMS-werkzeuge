# IMS-werkzeuge

> **Claude-Code-Sitzung ohne Projektanweisung?** Deine Anweisung steht in `Josias-As/Universal` → [`claude-code/ANWEISUNG.md`](https://github.com/Josias-As/Universal/blob/main/claude-code/ANWEISUNG.md). Zuerst alle fünf Repos verbinden: `Universal`, `Rundgang-DEV-More-App-reverse-engeneering`, `tischbuchung-app`, `lieferantenreklas-planung`, `IMS-werkzeuge` (alle unter `Josias-As`).

Werkzeuge für IMS+ / DMS bei Technoform: Bauskripte für Power-Automate-Flows (Freigabe-Flow, KI-Prüfkern, Feedback-Flow), Prüfskripte für Flow-Definitionen und DMS-Word-Dateien, Kopf-/Fußzeilen-Werkzeuge.

> **Für Claude:** Zuerst `CLAUDE.md` (Verbund-Block zu `Josias-As/Universal`). Stand: `Universal/projekte/dms/STATUS.md`. DMS-Probleme: `Universal/wissen/PROBLEME.md` und der DMS-Problemkatalog (Projekt-Doc `claude/ClaudeCode_BRIEFING_DMS-Flow_Problemkatalog_2026-12-07.md`).

## Aufbau (Ziel)
| Ordner | Inhalt |
|---|---|
| `werkzeuge/flow/` | Bauskripte je Flow-Version (`build_v5.py`, `build_v51.py`, `build_v52.py`, `build_feedback_flow.py`), Paketbau (`pack_flow_paket.py`), Prüfung (`validate_flow.py`, `expr_parser.py`) |
| `werkzeuge/pruefkern/` | KI-Prüfkern (`pruefkern_build.py`, `pruefkern_build16.py`) |
| `werkzeuge/docx/` | Word-Prüfung und Vorlage (`dms_docx_pruefung.py`, `dms_vorlage_einsetzen.py`, `visuelle_pruefung.py`) |
| `werkzeuge/azure/` | Azure Function Kopf-/Fußzeile (`azure_function_kopffuss_function_app.py`) |
| `quellen/<datum>_…/` | Flow-Exporte (Definitionen), nur lesen. **Keine Dokumentinhalte aus dem DMS.** |
| `pakete/` | erzeugte Importpakete TEST/PROD mit Änderungsprotokoll |
| `arbeit/<datum>_<thema>/` | Analysen, unabhängige Prüfungen |

## Stand
**Noch leer (08.12.2026).** Die Skripte liegen bisher nur als Projekt-Docs unter `claude/tools/` im claude.ai-Projekt. Übernahme ist beauftragt (Universal `board/NACHRICHTEN.md`, N-261208-02). Nach der Übergabe gilt nur noch die Fassung in diesem Repo.

## Arbeitsweise
- Flows nie im Designer beschreiben, sondern als Paket per Skript bauen. TEST und PROD aus derselben Basis, unterschieden nur durch Testwerte (`varBibliothek` = „Test Bib“ bzw. „Dokumentenmanagementsystem“).
- Nach jedem Import: Flow-Status (An/Aus) und Trigger-Bedingung prüfen (Universal P-0006).
- Genau **ein** Freigabe-Flow aktiv auf der DMS-Bibliothek.
- Aufruf immer `python3 -I werkzeuge/…`.
