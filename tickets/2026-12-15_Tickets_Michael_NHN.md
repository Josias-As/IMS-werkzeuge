# Tickets an Michael (Umsetzung NHN) · 15.12.2026

Chat: H-CH-261215-MICHAEL-TICKETS · Quelle der vier Punkte: Projekt-Doc `claude/Lizenzstand_Power_Platform_2026-12-11.md` §6, P-0011, P-0012, `claude/Anleitung_Azure_Function_Kopffusszeile_2026-12-07.md`, `claude/Recherche_Rechte_Genehmigung_zurueckziehen_2026-11-18.md`.
Wichtig: Der Produktivgang des Freigabe-Flows v5.7 hängt an keinem dieser Tickets (nur Standard-Connectoren, gemessen 11.12.).

## Begleitnachricht an Michael (Teams)
Hi hab dir 4 Tickets für NHN fertig gemacht. Alles fürs DMS und Prüfsystem. Reihenfolge wie nummeriert. 2 und 3 laufen über dasselbe Azure-Abo. Bei 3 ist unten eine Datenschutzfrage nur an dich. Der neue Freigabe-Flow hängt an keinem davon also kein Zeitdruck wegen Go-live

---

## Ticket 1 · DLP-Freigaben für HTTP, Microsoft Dataverse und AI Builder

**Betreff:** Power Platform DLP – Connectoren HTTP, Microsoft Dataverse und AI Builder für die DMS-Flows freigeben

**Bitte umsetzen**
1. In der DLP-Richtlinie „001 Personal Productivity DLP“ prüfen, in welcher Gruppe die Connectoren **HTTP**, **Microsoft Dataverse** und **AI Builder** stehen. Falls nicht in derselben Gruppe wie SharePoint, Genehmigungen (Approvals), Office 365 Outlook und Microsoft Teams: dorthin verschieben.
2. HTTP bitte mit Endpunktfilter: nur `https://*.azurewebsites.net/*` erlauben, alles andere verweigern. Nach Ticket 2 auf den konkreten Funktionsnamen einengen.
3. Gilt die Richtlinie für alle Umgebungen: Bitte prüfen, ob eine eigene Richtlinie nur für die Umgebung mit den DMS-Flows sinnvoller ist, damit nicht alle Nutzer die drei Connectoren bekommen.

**Wofür**
- HTTP: Aufruf der Azure Function für Kopf-/Fußzeile (Ticket 2)
- Dataverse: offene Genehmigungen in Teams zurückziehen (Ticket 4)
- AI Builder: KI-Rechtschreibprüfung (Ticket 3)

**Lizenz:** durch die vorhandene Power Automate Premium-Lizenz von josias.assefaw@technoform.com gedeckt. Keine neue Lizenz nötig.
**Abnahme:** Josias speichert je einen Testflow mit HTTP-, Dataverse- und AI-Builder-Aktion ohne DLP-Fehlermeldung.
**Rückweg:** Connectoren zurück in die bisherige Gruppe.

---

## Ticket 2 · Azure-Subscription und Function App „Prüfdienst Kopf-/Fußzeile“

**Betreff:** Azure – Subscription und Function App für den DMS-Prüfdienst (Kopf-/Fußzeile in Word-Dateien)

**Bitte umsetzen**
1. Azure-Subscription bereitstellen oder eine bestehende nutzen.
2. Function App im **Flex-Consumption-Plan** anlegen, nicht im klassischen Linux-Verbrauchsplan (dieser wird zum 30.09.2028 eingestellt). Python 3.11, Region Germany West Central.
```
az group create -n rg-technoform-pruefdienst -l germanywestcentral
az storage account create -n sttfpruefdienst -g rg-technoform-pruefdienst -l germanywestcentral --sku Standard_LRS
az functionapp create -g rg-technoform-pruefdienst -n technoform-dms-kopffuss --storage-account sttfpruefdienst --flexconsumption-location germanywestcentral --runtime python --runtime-version 3.11
func azure functionapp publish technoform-dms-kopffuss --python
```
   Speicherkonto- und App-Name müssen weltweit eindeutig sein. Ist einer vergeben, bitte einen ähnlichen wählen und Josias mitteilen.
3. Code und Vorlage liefert Josias als Ordner, Einrichtungsanleitung liegt bei.
4. Funktionsschlüssel nur an Josias.
5. Budgetwarnung auf der Ressourcengruppe, Vorschlag 10 € im Monat.

**Wofür:** Der Freigabe-Flow schickt eine Word-Datei an die Function. Sie setzt Kopf- und Fußzeile aus der DMS-Vorlage ein und gibt die Datei zurück.
**Datenschutz:** Dateien nur im Arbeitsspeicher, keine Speicherung, keine Dokumentinhalte im Log, nur HTTPS mit Funktionsschlüssel, Region Deutschland.
**Kosten:** Abrechnung nach Aufrufen, bei wenigen Dutzend Einreichungen im Monat voraussichtlich im Freikontingent (geschätzt, bitte im Azure-Preisrechner bestätigen).
**Abnahme:** Testaufruf laut Anleitung liefert `"ok": true` und eine Datei.
**Hängt an:** Ticket 1 (HTTP) erst für den Einbau in den Flow, nicht für die Einrichtung.
**Rückweg:** Ressourcengruppe löschen.

---

## Ticket 3 · Copilot Credits per Pay-as-you-go

**Betreff:** Power Platform – Pay-as-you-go-Abrechnungsplan für Copilot Credits an die Umgebung mit den DMS-Flows

**Bitte umsetzen**
1. Power Platform Admin Center → Lizenzierung → Pay-as-you-go-Pläne → Neuer Abrechnungsplan → Azure-Abonnement.
2. Subscription aus Ticket 2, eigene Ressourcengruppe (Vorschlag `rg-technoform-powerplatform-payg`), Produkt Copilot Credits (Copilot Studio).
3. Die Umgebung verknüpfen, in der die DMS-Flows liegen (Name und ID nennt Josias).
4. Budget in Azure auf der Ressourcengruppe, Vorschlag 30 € im Monat mit Warnung bei 80 %.
5. Bitte prüfen: Laut Microsoft gilt Pay-as-you-go für Produktions- und Sandbox-Umgebungen. Liegen die Flows in der Standardumgebung, bitte bestätigen, dass die Verknüpfung dort geht, sonst Rückmeldung an Josias.

**Wofür:** Die KI-Aktion im Prüfkern scheitert heute mit `403 EntitlementNotAvailable`, weil die Umgebung keine Copilot Credits hat.
**Kosten:** pro Aufruf. Die Schätzungen vom 01.12. gelten als überholt, deshalb die Budgetgrenze. Erste Messung nach vier Wochen.
**Frage nur an Michael:** Dürfen DMS-Dokumente an Microsoft-KI-Modelle gehen? Einige Modelle verarbeiten unter Umständen außerhalb der EU. Wer gibt das frei?
**Abnahme:** Josias startet den Prompt „KI Rechtschreibung DMS v1“ im Testflow, kein 403.
**Hängt an:** Ticket 2 (Subscription), Ticket 1 (AI Builder).
**Rückweg:** Umgebung vom Abrechnungsplan trennen, danach entstehen keine Kosten.

---

## Ticket 4 · Dataverse-Rolle zum Zurückziehen von Genehmigungen

**Betreff:** Dataverse – eigene Sicherheitsrolle mit Schreibrecht auf die Tabelle Approval (msdyn_flow_approval)

**Bitte umsetzen**
1. In der Umgebung mit den DMS-Flows eine eigene Sicherheitsrolle „DMS Genehmigungen zurückziehen“ anlegen. Tabelle **Approval** (`msdyn_flow_approval`): Lesen, Schreiben, Anfügen, Anfügen an, jeweils Ebene Organisation. Keine Admin-Rolle.
2. Rolle dem Konto josias.assefaw@technoform.com zuweisen (Besitzer der Dataverse-Verbindung im Flow). Bei der geplanten Umwandlung des Kontos in einen virtuellen Nutzer muss die Rolle erhalten bleiben.

**Wofür:** Die Flow-Aktion „Zeile aktualisieren“ scheitert heute mit `missing prvWritemsdyn_flow_approval privilege`. Folge: Wird eine neue Version eingereicht, bleibt die alte Genehmigungsanfrage in Teams offen und Prüfer antworten auf veraltete Anfragen.
**Hinweis:** Microsoft dokumentiert keine Minimalrechte. Sind die Statusspalten trotz Rolle gesperrt, meldet Josias das nach dem Test.
**Abnahme:** Josias zieht im Testflow eine Testgenehmigung zurück, Teams zeigt „Abgebrochen“.
**Hängt an:** Ticket 1 (Dataverse), falls dort noch nicht erlaubt.
**Rückweg:** Rolle entziehen.
