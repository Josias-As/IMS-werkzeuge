// Office Script "VorsorgeImport" für /sites/Betriebsarzt1
// Liest den Personio-Export (erstes Blatt, Kopfzeile in Zeile 1) und gibt pro Person und Untersuchung
// einen Datensatz zurück, der in den Arbeitszeitraum (Quartalsende + Puffer) fällt.
// Aufruf aus dem Flow "Vorsorge – Täglich" über "Skript aus SharePoint-Bibliothek ausführen".
// Parameter configJson: { today, bufferDays, domain, examTypes[], rules[] } (siehe Interfaces).

interface ExamTypeCfg {
  title: string;          // ExamTypes.Title, wird als Cases.ExamCode gespeichert
  gcode: string;          // ExamTypes.GCode, z. B. "G20" oder "JArbSchG"
  active: boolean;        // ExamTypes.Active
  intervalMonths: number; // ExamTypes.OfferIntervalMonths, Ersatz-Fälligkeit nach "zuletzt angeboten"
}
interface RuleCfg {
  exam: string;           // ExamRules.ExamCode (= ExamTypes.Title)
  area: string;           // ExamRules.Area, "*" = Standard
  type: string;           // ExamRules.ObligationType: "Pflicht" oder "Angebot"
}
interface Config {
  today: string;          // yyyy-MM-dd (SimDate oder heute)
  bufferDays: number;     // Settings.QuarterBufferDays
  domain: string;         // Settings.AllowedMailDomain, leer = alle erlaubt
  examTypes: ExamTypeCfg[];
  rules: RuleCfg[];
}
interface CaseRow {
  key: string;
  email: string;
  firstName: string;
  lastName: string;
  department: string;
  position: string;
  costCenter: string;
  examCode: string;
  validUntil: string;
  lastOfferedAt: string;
  dueDate: string;
  obligationType: string;
  ruleUsed: string;
  status: string;
  note: string;
}
interface ExamColumns {
  exam: ExamTypeCfg;
  validCol: number;
  offeredCol: number;
}
interface Result {
  ok: boolean;
  sheet: string;
  cutoff: string;
  rowsRead: number;
  rows: CaseRow[];
  messages: string[];
  skippedInactive: number;
  skippedBeyondCutoff: number;
  allKeys: string[];      // alle Schlüssel im Export (auch nach dem Stichtag), für den Abgleich
  allPairs: string[];     // alle Kombinationen "email|examCode" im Export
}

function main(workbook: ExcelScript.Workbook, configJson: string): string {
  const cfg: Config = JSON.parse(configJson) as Config;
  const ws = workbook.getWorksheets()[0];
  const used = ws.getUsedRange(true);
  const res: Result = {
    ok: true, sheet: ws.getName(), cutoff: "", rowsRead: 0, rows: [], messages: [],
    skippedInactive: 0, skippedBeyondCutoff: 0, allKeys: [], allPairs: []
  };
  if (!used) {
    res.ok = false;
    res.messages.push("Die Datei ist leer.");
    return JSON.stringify(res);
  }
  const values = used.getValues() as (string | number | boolean)[][];
  return JSON.stringify(processValues(values, cfg, res));
}

function processValues(values: (string | number | boolean)[][], cfg: Config, res: Result): Result {
  const today = cfg.today;
  res.cutoff = addDays(quarterEnd(today), cfg.bufferDays);
  const header = values[0].map(h => String(h).trim());
  const col = (prefix: string): number => header.findIndex(h => h.toLowerCase().startsWith(prefix.toLowerCase()));
  const cFirst = col("Vorname");
  const cLast = col("Nachname");
  const cMail = col("E-Mail");
  const cDept = col("Abteilung");
  const cPos = col("Position");
  const cCost = col("Kostenstelle");
  if (cMail < 0 || cFirst < 0 || cLast < 0 || cDept < 0) {
    res.ok = false;
    res.messages.push("Pflichtspalte fehlt (Vorname, Nachname, E-Mail oder Abteilung). Kopfzeile: " + header.join(" | "));
    return res;
  }
  const known = new Set<number>([cFirst, cLast, cMail, cDept, cPos, cCost]);
  const exams: ExamColumns[] = cfg.examTypes.map(e => ({ exam: e, validCol: -1, offeredCol: -1 }));
  header.forEach((h, i) => {
    if (known.has(i) || h === "") { return; }
    const ex = exams.find(x => matchesGCode(h, x.exam.gcode));
    if (!ex) {
      res.messages.push(`Unbekannte Spalte wird ignoriert: "${h}"`);
      return;
    }
    if (h.toLowerCase().indexOf("angeboten") >= 0) { ex.offeredCol = i; } else { ex.validCol = i; }
  });
  const missingCols = exams.filter(x => x.validCol < 0 && x.offeredCol < 0);
  missingCols.forEach(x => res.messages.push(`Keine Spalte im Export für ${x.exam.gcode} (${x.exam.title}).`));
  if (missingCols.some(x => x.exam.active)) {
    res.ok = false;
    res.messages.push("Import abgebrochen: Für eine aktive Untersuchung fehlt die Spalte. Wurde der Export geändert? Nichts wurde verändert.");
    return res;
  }
  const seen = new Set<string>();

  for (let r = 1; r < values.length; r++) {
    const row = values[r];
    if (row.every(v => String(v).trim() === "")) { continue; }
    res.rowsRead++;
    const email = String(row[cMail]).trim().toLowerCase();
    const person = {
      firstName: String(row[cFirst]).trim(),
      lastName: String(row[cLast]).trim(),
      department: String(row[cDept]).trim(),
      position: cPos >= 0 ? String(row[cPos]).trim() : "",
      costCenter: cCost >= 0 ? String(row[cCost]).trim() : ""
    };
    const mailProblem = checkMail(email, cfg.domain);
    for (const ex of exams) {
      const validUntil = ex.validCol >= 0 ? toIso(row[ex.validCol]) : "";
      const offered = ex.offeredCol >= 0 ? toIso(row[ex.offeredCol]) : "";
      const rawValid = ex.validCol >= 0 ? String(row[ex.validCol]).trim() : "";
      const rawOffered = ex.offeredCol >= 0 ? String(row[ex.offeredCol]).trim() : "";
      if (rawValid === "" && rawOffered === "") { continue; }
      const key = [email, ex.exam.title, validUntil || "-", offered || "-"].join("|");
      res.allKeys.push(key);
      res.allPairs.push(email + "|" + ex.exam.title);
      if (!ex.exam.active) { res.skippedInactive++; continue; }
      if (seen.has(key)) { res.messages.push(`Doppelte Zeile übersprungen: Zeile ${r + 1}, ${ex.exam.title}`); continue; }
      seen.add(key);
      const notes: string[] = [];
      if (mailProblem !== "") { notes.push(mailProblem); }
      if (rawValid !== "" && validUntil === "") { notes.push(`"gültig bis" ist kein Datum: ${rawValid}`); }
      if (rawOffered !== "" && offered === "") { notes.push(`"zuletzt angeboten" ist kein Datum: ${rawOffered}`); }
      if (offered !== "" && offered > today) { notes.push(`"zuletzt angeboten" liegt in der Zukunft (${offered})`); }
      let due = validUntil;
      if (offered !== "" && offered <= today) {
        const byOffer = addMonths(offered, ex.exam.intervalMonths);
        if (due === "" || byOffer > due) { due = byOffer; }
      }
      if (due === "" && notes.length === 0) { notes.push("Keine Fälligkeit ableitbar"); }
      if (due !== "" && due > res.cutoff) {
        res.skippedBeyondCutoff++;
        if (notes.length > 0) {
          res.messages.push(`Datenfehler (später fällig, kein Vorgang angelegt): Zeile ${r + 1}, ${ex.exam.title}: ${notes.join("; ")}`);
        }
        continue;
      }
      const rule = findRule(cfg.rules, ex.exam.title, person.department);
      let status = "Neu";
      if (notes.length > 0) { status = "Datenfehler"; }
      else if (!rule || (rule.type !== "Pflicht" && rule.type !== "Angebot")) { status = "Regel fehlt"; }
      else if (due < today) { status = "Altfall"; }
      res.rows.push({
        key: key,
        email: email,
        firstName: person.firstName,
        lastName: person.lastName,
        department: person.department,
        position: person.position,
        costCenter: person.costCenter,
        examCode: ex.exam.title,
        validUntil: validUntil,
        lastOfferedAt: offered,
        dueDate: due,
        obligationType: rule ? rule.type : "",
        ruleUsed: rule ? `${rule.exam} / ${rule.area}` : "",
        status: status,
        note: notes.join("; ")
      });
    }
  }
  return res;
}

function matchesGCode(header: string, gcode: string): boolean {
  const h = header.toLowerCase();
  const g = gcode.toLowerCase().trim();
  if (g === "") { return false; }
  if (/^g\d+$/.test(g)) {
    return h.startsWith(g + " ") || h.startsWith(g + "/");
  }
  return h.indexOf(g) >= 0;
}

function findRule(rules: RuleCfg[], exam: string, area: string): RuleCfg | undefined {
  const a = area.trim().toLowerCase();
  return rules.find(x => x.exam === exam && x.area.trim().toLowerCase() === a)
    || rules.find(x => x.exam === exam && x.area.trim() === "*");
}

function checkMail(email: string, domain: string): string {
  if (!/^[^@\s;,]+@[^@\s;,]+\.[a-z]{2,}$/.test(email)) { return `E-Mail ungültig: "${email}"`; }
  const d = domain.trim().toLowerCase();
  if (d !== "" && !email.endsWith("@" + d)) { return `E-Mail ist keine @${d}-Adresse`; }
  return "";
}

function toIso(v: string | number | boolean): string {
  if (typeof v === "number" && v > 1) {
    const ms = Math.round((v - 25569) * 86400000);
    return new Date(ms).toISOString().substring(0, 10);
  }
  const s = String(v).trim();
  let m = /^(\d{1,2})\.(\d{1,2})\.(\d{4})$/.exec(s);
  if (m) { return iso(Number(m[3]), Number(m[2]), Number(m[1])); }
  m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s);
  if (m) { return iso(Number(m[1]), Number(m[2]), Number(m[3])); }
  return "";
}

function iso(y: number, mo: number, d: number): string {
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) { return ""; }
  return dt.toISOString().substring(0, 10);
}

function parts(isoDate: string): number[] {
  return isoDate.split("-").map(x => Number(x));
}

function addDays(isoDate: string, days: number): string {
  const p = parts(isoDate);
  return new Date(Date.UTC(p[0], p[1] - 1, p[2] + days)).toISOString().substring(0, 10);
}

function addMonths(isoDate: string, months: number): string {
  const p = parts(isoDate);
  const target = new Date(Date.UTC(p[0], p[1] - 1 + months, 1));
  const lastDay = new Date(Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0)).getUTCDate();
  return new Date(Date.UTC(target.getUTCFullYear(), target.getUTCMonth(), Math.min(p[2], lastDay)))
    .toISOString().substring(0, 10);
}

function quarterEnd(isoDate: string): string {
  const p = parts(isoDate);
  const q = Math.floor((p[1] - 1) / 3);
  return new Date(Date.UTC(p[0], q * 3 + 3, 0)).toISOString().substring(0, 10);
}
