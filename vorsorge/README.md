# Vorsorge-System (arbeitsmedizinische Vorsorge) – Werkzeuge

**Warum liegt das hier?** Für das Vorsorge-System gibt es kein eigenes Repo. `IMS-werkzeuge` ist das Werkzeug-Repo für Power-Automate-Bauskripte, deshalb liegt der Code in diesem Unterordner. `Josias-As/Universal` bleibt bewusst allgemein (Entscheidung Josias, 15.12.2026). Wenn das Projekt wächst: eigenes Repo anlegen und diesen Ordner umziehen.

**Nie ins Repo:** Personio-Exporte, Namen, Mailadressen, Untersuchungsdaten. Nur Code, Schemas, Bauanleitungen.

| Pfad | Inhalt |
|---|---|
| `office-script/VorsorgeImport.ts` | Office Script, liest den Personio-Export (.xlsx) und liefert JSON an den Flow „Vorsorge – Täglich“ |
| `build/` | Bauskript für die Importpakete (folgt) |
| `sharepoint/` | Konsolen-Scripts für Spalten/Listen auf `/sites/Betriebsarzt1` (folgt) |

Site: `https://technoformgroup.sharepoint.com/sites/Betriebsarzt1`
Konzept und Entscheidungen: claude.ai-Projekt „Technoform Share Point“, `claude/POSTAUSGANG/Entscheidungen_Vorsorge_v3_2026-12-15.md`; Übersicht für Kollegen: Artifact „Vorsorge-System: Aufbau“.

## Office Script testen (lokal, ohne echte Daten im Repo)
Das Script wurde am 15.12.2026 mit `tsc --strict` übersetzt und gegen einen Muster-Export (nicht im Repo) mit Stichtagen 15.12.2026, 10.06.2027 und 05.01.2028 gelaufen.
