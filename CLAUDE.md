# CLAUDE.md – IMS-werkzeuge (IMS+ / DMS)

> **Verbund (zuerst lesen):** Dieses Repo gehört zu Josias' Claude-Verbund. Wissenszentrale ist `Josias-As/Universal`.
> Claude-Code-Sitzung → `Universal/claude-code/ANWEISUNG.md` (alle Repos verbinden), dann `START.md`. claude.ai-Chat → `Universal/START_HIER.md`. Zweitkonto → `Universal/vorlagen/STARTPROMPT_ZWEITKONTO.md`.
> Fehlt `Universal` im Arbeitsordner: `add_repo` Josias-As/Universal (push) oder `git clone https://github.com/Josias-As/Universal.git`.
> Vor jeder Fehlersuche `Universal/wissen/PROBLEME.md` lesen, nach jeder Lösung dort eintragen. Stand: `Universal/projekte/dms/STATUS.md`. Wer baut gerade: `Universal/register/CHATS.md`.

Stand: 08.12.2026 (Erstanlage durch H-CH-261208-VERBUND). Kennzeichnung: **belegt**, **gemessen**, **geschlussfolgert**, **UNSICHER**.

## 1. Rahmen
- DMS ist **live** (`/sites/IMSKonzept`, Bibliothek „Dokumentenmanagementsystem“, Testbibliothek „Test Bib“). Freigabe QM → TM per Flow. Josias importiert Pakete selbst. Claude ändert produktive Flows nie direkt.
- Admin-Themen (Credits, Azure, Dataverse-Rollen, Lizenzen) über Michael; er beauftragt NHN.

## 2. Regeln, die hier schon teuer waren (Details im DMS-Problemkatalog)
- Nie „Update file properties“ auf der Bibliothek, auf die der Flow triggert (Endlosschleife). `validateUpdateListItem` mit `bNewDocumentUpdate: true`.
- `validateUpdateListItem` meldet HTTP 200 auch bei Feldfehlern → `HasException` immer auswerten. Datum seit 13.11. als `dd.MM.yyyy` (Site Deutsch).
- Sperrprüfung **vor** jedem `checkout()`; `checkout()` ist nicht idempotent und kennt keine `sharedLockId`.
- Nach einem Zusammenlauf zweier Zweige nichts referenzieren, das nur in einem Zweig läuft (runAfter-Denken).
- Bibliothek nur in `varBibliothek` + Trigger, Schutzprüfung `SCHUTZ_BIBLIOTHEK` vor dem ersten Schreiben.
- Genau ein Freigabe-Flow aktiv. Nach Import Status und Trigger-Bedingung prüfen.
- Massenläufe nur mit Trigger-Parallelität und Blöcken (Drosselung).
- Flow-Exporte vollständig analysieren: jede Aktion, jeder Zweig, jedes `runAfter`.

## 3. Ordner
Siehe `README.md`. Werkzeuge immer mit `python3 -I`.

## 4. Stand
Siehe `Universal/projekte/dms/STATUS.md`. Werkzeuge noch nicht übernommen (N-261208-02).
