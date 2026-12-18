# Vorsorge-System (arbeitsmedizinische Vorsorge) – Werkzeuge

**Warum liegt das hier?** Für das Vorsorge-System gibt es kein eigenes Repo. `IMS-werkzeuge` ist das Werkzeug-Repo für Power-Automate-Bauskripte, deshalb liegt der Code in diesem Unterordner. `Josias-As/Universal` bleibt bewusst allgemein (Entscheidung Josias, 15.12.2026). Wenn das Projekt wächst: eigenes Repo anlegen und diesen Ordner umziehen.

**Nie ins Repo:** Personio-Exporte, Namen, Mailadressen, Untersuchungsdaten. Nur Code, Schemas, Bauanleitungen.

| Pfad | Inhalt |
|---|---|
| `office-script/VorsorgeImport.ts` | Office Script, liest den Personio-Export (.xlsx) und liefert JSON an den Flow „Vorsorge – Täglich“ |
| `ANLEITUNG_Einrichtung_v1.md` | Einrichtung, Testplan, Prüfbefunde, offene Punkte – **hier anfangen** |
| `build/build_vorsorge.py` | baut beide Importpakete aus den exportierten Vorlage-Flows (`VS Vorlage Taeglich`, `VS Vorlage Antwort`) |
| `pakete/` | `Vorsorge_Taeglich_v1.zip`, `Vorsorge_Antwort_v1.zip` (Stand 18.12.2026, unabhängig geprüft, noch nicht im Tenant getestet) |
| `sharepoint/schema_v3.js` | Konsolen-Script: Spalten, Liste Managers, Indizes, Settings, Vorlage INTENSIVE_OFFER |
| `test/Testexport_Vorsorge.xlsx` | Testexport mit 12 **erfundenen** Personen (Stichtag 21.12.2026) |
| `tools/` | statische Prüfer für Flow-Definitionen (Kopie aus dem claude.ai-Projekt) |

Neu bauen: `python3 -I build/build_vorsorge.py <Vorlage_Taeglich.zip> <Vorlage_Antwort.zip> <Zielordner>`, danach `tools/validate_flow.py` und `tools/expr_parser.py` auf beide `*_definition.json`.

Site: `https://technoformgroup.sharepoint.com/sites/Betriebsarzt1`
Konzept und Entscheidungen: claude.ai-Projekt „Technoform Share Point“, `claude/POSTAUSGANG/Entscheidungen_Vorsorge_v3_2026-12-15.md`; Übersicht für Kollegen: Artifact „Vorsorge-System: Aufbau“.

## Office Script testen (lokal, ohne echte Daten im Repo)
Das Script wurde am 15.12.2026 mit `tsc --strict` übersetzt und gegen einen Muster-Export (nicht im Repo) mit Stichtagen 15.12.2026, 10.06.2027 und 05.01.2028 gelaufen.
