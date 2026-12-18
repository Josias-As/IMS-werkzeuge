# Vorsorge-System v1: Einrichtung und erster Test (Stand 18.12.2026)

Zwei Flows auf `https://technoformgroup.sharepoint.com/sites/Betriebsarzt1`:

| Paket | Flow | Aufgabe |
|---|---|---|
| `Vorsorge_Antwort_v1.zip` | Vorsorge – Antwort | nimmt Ja/Nein auf Angebote entgegen (HTTP-Link aus der Mail, mit Bestätigungsseite) |
| `Vorsorge_Taeglich_v1.zip` | Vorsorge – Täglich | Mo–Fr 6:15: Import, Bescheinigungen, Abschließen, Fristen, Mails, Tagesmail an People |

Solange `Settings.TestMode` = Ja ist, gehen **alle** Mails an `TestRecipient`, mit `[TEST an …]` im Betreff.
Notschalter: `Settings.Enabled` = Nein → beide Flows tun nichts.

## Schritt 1: SharePoint vorbereiten (5 Min.)
1. Betriebsarzt1 im Browser öffnen → F12 → Konsole → Inhalt von `sharepoint/schema_v3.js` einfügen → Enter.
2. Danach `copy(vsOut)` eingeben und die Ausgabe an Claude schicken.
   Das Skript legt an: Liste `Managers` (5 Abteilungen), Spalten `Settings.LeadDays/QuarterBufferDays/AllowedMailDomain/AnswerFlowUrl/SendFromPeopleMailbox`, `Cases.AnswerToken/ArchivedInPersonio` („In Personio erledigt“), Untersuchung `JArbSchG 33` (aus), Vorlage `INTENSIVE_OFFER`. Es setzt `TestMode` = Ja, `PeopleMail` = personaler.oesde@technoform.com, `ImportReminderDays` = 95 (Quartal).
   Es schreibt Einträge auf demselben Weg wie die Flows. Kommt dort ein FEHLER, sofort melden, bevor die Flows importiert werden.

## Schritt 2: Office Script aktualisieren
Der Code hat sich am 18.12. geändert: Er liefert alle Schlüssel für den Abgleich, bricht ab, wenn für eine aktive Untersuchung die Spalte fehlt, überspringt doppelte Zeilen, setzt bei unbekanntem Typ „Regel fehlt“ und nimmt als Fälligkeit das **spätere** von „gültig bis“ und „zuletzt angeboten + Intervall“.
1. Excel im Browser (z. B. `Import/Vorlage.xlsx`) → Automatisieren → Alle Skripts → `VorsorgeImport` → Bearbeiten.
2. Code komplett durch `office-script/VorsorgeImport.ts` (Stand 18.12.) ersetzen → Skript speichern.
3. OneDrive → Dokumente → Office-Skripts → `VorsorgeImport.osts` herunterladen → in **Betriebsarzt → Scripts** hochladen und die vorhandene Datei **ersetzen** (gleicher Name, die Flow-Aktion zeigt auf genau diese Datei).

## Schritt 3: Antwort-Flow importieren
1. Power Automate → My flows → Import → Import Package (Legacy) → `Vorsorge_Antwort_v1.zip`.
2. Bei „Import setup“: **Create as new**, SharePoint-Verbindung auswählen → Import.
3. Flow öffnen → Trigger „When a HTTP request is received“ → **HTTP URL kopieren**.
4. In der Liste `Settings`, Eintrag `Main`, Spalte `AnswerFlowUrl` die URL einfügen.
5. Flow **einschalten**.

## Schritt 4: Täglichen Flow importieren
1. Import Package → `Vorsorge_Taeglich_v1.zip` → Create as new → SharePoint-, Outlook- und Excel-Verbindung auswählen → Import.
2. Flow **ausgeschaltet lassen**, bis der Test durch ist. Manuell starten geht trotzdem (Test → Manually).

## Schritt 5: Erster Test mit erfundenen Personen
1. `Settings.SimDate` = **21.12.2026** setzen, `TestMode` = Ja prüfen.
2. `Testexport_Vorsorge.xlsx` in die Bibliothek **Import** hochladen (enthält nur erfundene Personen, alle Mails gehen an TestRecipient).
3. Flow „Vorsorge – Täglich“ → Test → Manually → Run.
4. Erwartet (gemessen mit dem Office Script gegen die Testdatei, Stichtag 21.12.2026):
   - Liste `Cases`: 9 neue Vorgänge (6 Neu, 1 Altfall, 2 Datenfehler), die Testdatei ist im Papierkorb.
   - Mails an dich: 1 Einladung Test01 (zwei Untersuchungen in **einer** Mail) + Arzt-Info dazu, 1 Einladung Test11 + Arzt-Info, Angebote an Test02, Test03, Test07 (mit Ja/Nein-Knöpfen), 1 Tagesmail.
   - Tagesmail: Import-Zusammenfassung (12 Personen, 9 neue Vorgänge) und offene Aufgaben: Altfall prüfen 1, Daten korrigieren 2.
5. Ja/Nein testen: In der Angebotsmail Test02 auf „Ja“ klicken → Bestätigungsseite → „Antwort bestätigen“. Test03: „Nein“. Danach in `Cases` prüfen: Zugesagt bzw. Abgelehnt.
6. `SimDate` = 22.12.2026 → Flow erneut starten → Arzt-Info + Mail mit Kontakt für Test02.
7. Intensivphase: `SimDate` = 19.01.2027 → starten → Intensiv-Mail an Test07 (Angebot ohne Antwort, neue Knöpfe; die alten Knöpfe zeigen danach „nicht mehr gültig“) und an Test01/Test11, sofern noch offen.
8. Fälligkeit: `SimDate` = 05.02.2027 → starten → Test07 „Keine Antwort“, Test01 und Test11 als **VERSTOSS** in der Tagesmail (Führungskraft „nicht hinterlegt“, solange `Managers` leer ist).
9. Bescheinigung: Eine beliebige PDF als `V-xxxx Test.pdf` (Nummer aus der Einladung) in `Certificates` hochladen → starten → Status „Bescheinigung da“. Dann bei dem Vorgang „In Personio erledigt“ = Ja → starten → PDF ist weg (auch nicht im Papierkorb), Vorgang ohne Namen, Status Abgeschlossen.
10. Danach: `SimDate` leeren, Testvorgänge in `Cases` löschen.

## Achtung: TestMode ist kein Probelauf
TestMode leitet nur die **Mails** um. Status, Token und Zeitstempel werden echt geschrieben. Deshalb im Test **nur** `Testexport_Vorsorge.xlsx` hochladen, nie den echten Export. Vor dem echten Start alle Testvorgänge in `Cases` löschen.

## Unabhängige Prüfung (18.12.2026)
Ein Prüf-Agent mit frischem Kontext hat beide Flows geprüft (25 Befunde). Eingebaut:
- Unvollständiger Export: Fehlt für eine aktive Untersuchung die Spalte, bricht der Import ab. Fehlen mehr als 30 % der offenen Vorgänge (und mehr als 5), wird der Abgleich übersprungen und gemeldet.
- „Nicht im Export“ merkt sich den alten Status und kehrt zurück, wenn der Fall wieder im Export steht. „Regel fehlt“/„Datenfehler“ werden beim nächsten Import neu bewertet. Fehlende Fallnummer wird nachgetragen.
- `CertificateFileId` (Zahl) wird nirgends mehr mit `empty()` geprüft.
- Fällt der Kopf aus (Listen nicht lesbar), laufen die anderen Teile nicht los. Fehlermail an eine feste Adresse, auch bei Zeitüberschreitung und bei Fehlern in Teilschritten.
- Regeln im Fristen-Teil laufen unabhängig voneinander weiter.
- Keine Intensiv-Mail direkt nach einer Zusage (frühestens 7 Tage nach der Arzt-Info).
- Überfällige „Neu“-Fälle werden „Altfall“ statt noch ein Angebot zu bekommen. Nur Typ Pflicht/Angebot startet.
- Bescheinigung wird beim Abschließen erst gelöscht, wenn kein anderer offener Fall der Batch sie braucht. Scheitert das Löschen, bleibt der Fall offen. Zweite Bescheinigung zu einer Batch wird eigens gemeldet.
- Nur Dateien direkt in `Import` werden gelesen. Ampel nur für laufende Fälle. Leere Mailvorlagen fallen auf den Standardtext zurück. Indizes auf `Cases`.

Bewusst offen (mit People/Julia klären oder später):
- **Fälligkeitsregel:** Mit „späteres Datum gewinnt“ fallen im echten Export 2 der 3 Altfälle weg, weil dort „zuletzt angeboten“ neuer ist als „gültig bis“. Ob ein neues Angebot die Frist wirklich verschiebt, muss People bestätigen.
- Scheitert eine Mail, ist der Status schon gesetzt. Der Fall steht in der Tagesmail unter „Fehler“, und es kommt eine Fehlermail. Dann Status von Hand zurück auf „Neu“.
- Bündelung pro Person nur für Fälle, die am selben Tag starten. Intensiv-Mail bei Pflicht läuft über den ersten Fall der Batch.
- Verstoßmeldung frühestens 14 Tage nach der Einladung (`MinDaysAfterInvite`), bitte mit People bestätigen.
- Datenschutz: Der Grabstein enthält im Schlüssel die Mailadresse. Der Ausführungsverlauf der Flows zeigt 28 Tage lang Namen. „Nicht im Export“ wird nie automatisch gelöscht. Löschfristen mit People/Betriebsrat klären.

## Was ungetestet ist (UNSICHER, im ersten Lauf prüfen)
- Datei-ID für das Office Script über `_api/v2.0/drives/…/root:/<Datei>` (Aktion `Get_Import_DriveItem`).
- Schreiben per REST mit `odata=nometadata` ohne Typangabe (prüft Schritt 1 schon vorher).
- `DELETE` auf ein Bibliothekselement löscht endgültig (Testschritt 9 prüft das).
- Bestätigungsseite: HTML-Antwort des HTTP-Triggers wird im Browser als Seite angezeigt.

## Umstellung auf echten Betrieb (erst nach bestandenem Test)
`Managers` füllen, `DoctorMail` prüfen, Mailtexte in `MailTemplates` mit People abstimmen, Send-As für people@ über Michael → `SendFromPeopleMailbox` = Ja, `SimDate` leer, `TestMode` = Nein, Flow „Vorsorge – Täglich“ einschalten.
