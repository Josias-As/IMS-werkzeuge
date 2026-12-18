# Baut die Importpakete "Vorsorge - Taeglich" und "Vorsorge - Antwort" aus den exportierten Vorlagen.
# Aufruf: python3 -I build_vorsorge.py <vorlage_taeglich.zip> <vorlage_antwort.zip> <zielordner>
# Stand 18.12.2026. Konzept: claude.ai-Projekt, claude/POSTAUSGANG/Entscheidungen_Vorsorge_v3_2026-12-15.md
import json, sys, os, copy, zipfile, tempfile, shutil

VT, VA, OUT = sys.argv[1:4]
SITE = "https://technoformgroup.sharepoint.com/sites/Betriebsarzt1"
TZ = "W. Europe Standard Time"
S = ["Succeeded"]
ALL = ["Succeeded", "Failed", "Skipped", "TimedOut"]
FAIL = ["Failed", "TimedOut"]


def load(zp):
    tmp = tempfile.mkdtemp()
    with zipfile.ZipFile(zp) as z:
        z.extractall(tmp)
    fl = [p for p in os.listdir(os.path.join(tmp, "Microsoft.Flow/flows")) if p != "manifest.json"]
    assert len(fl) == 1
    fp = os.path.join(tmp, "Microsoft.Flow/flows", fl[0], "definition.json")
    return tmp, fp, json.load(open(fp, encoding="utf-8-sig"))


def pack(tmp, fp, d, name, ziel):
    json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    mp = os.path.join(tmp, "manifest.json")
    m = json.load(open(mp, encoding="utf-8-sig"))
    m["details"]["displayName"] = name
    for v in m["resources"].values():
        if v.get("type") == "Microsoft.Flow/flows":
            v["details"]["displayName"] = name
            v["suggestedCreationType"] = "New"
    json.dump(m, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
    if os.path.exists(ziel):
        os.remove(ziel)
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(tmp):
            for f in files:
                p = os.path.join(root, f)
                z.write(p, os.path.relpath(p, tmp).replace(os.sep, "/"))


def find_op(acts, op):
    for a in acts.values():
        if a.get("inputs", {}).get("host", {}).get("operationId") == op:
            return a
    raise SystemExit("operationId fehlt in der Vorlage: " + op)


# ---------------------------------------------------------------- Bausteine
class Flow:
    def __init__(self, tpl_actions):
        self.tpl = {op: find_op(tpl_actions, op) for op in
                    [o for o in ("HttpRequest", "SendEmailV2", "SharedMailboxSendEmailV2", "RunScriptProdV2")
                     if any(a.get("inputs", {}).get("host", {}).get("operationId") == o for a in tpl_actions.values())]}

    def conn(self, op, params):
        a = copy.deepcopy(self.tpl[op])
        a.pop("metadata", None)
        a["inputs"]["parameters"] = params
        a["runAfter"] = {}
        return a

    def http(self, method, uri, body=None, merge=False, delete=False):
        h = {"Accept": "application/json;odata=nometadata"}
        if body is not None:
            h["Content-Type"] = "application/json;odata=nometadata"
        if merge:
            h["X-HTTP-Method"] = "MERGE"
            h["IF-MATCH"] = "*"
        if delete:
            h["IF-MATCH"] = "*"
        p = {"dataset": SITE, "parameters/method": method, "parameters/uri": uri, "parameters/headers": h}
        if body is not None:
            p["parameters/body"] = body
        return self.conn("HttpRequest", p)


def seq(items, first_after=None):
    """items: Liste (name, action[, runAfter-Status]). Kettet runAfter in Reihenfolge."""
    out, prev = {}, None
    for it in items:
        n, a = it[0], it[1]
        st = it[2] if len(it) > 2 else S
        if prev is None:
            a["runAfter"] = first_after or {}
        else:
            a["runAfter"] = {prev: st}
        out[n] = a
        prev = n
    return out


def compose(x):
    return {"type": "Compose", "inputs": x, "runAfter": {}}


def query(frm, where):
    return {"type": "Query", "inputs": {"from": frm, "where": where}, "runAfter": {}}


def select(frm, sel):
    return {"type": "Select", "inputs": {"from": frm, "select": sel}, "runAfter": {}}


def cond(expr, yes, no=None):
    a = {"type": "If", "expression": {"and": [{"equals": [expr, True]}]}, "actions": yes, "runAfter": {}}
    a["else"] = {"actions": no or {}}
    return a


def foreach(over, acts):
    return {"type": "Foreach", "foreach": over, "actions": acts, "runAfter": {},
            "runtimeConfiguration": {"concurrency": {"repetitions": 1}}}


def scope(acts):
    return {"type": "Scope", "actions": acts, "runAfter": {}}


def append(var, val):
    return {"type": "AppendToArrayVariable", "inputs": {"name": var, "value": val}, "runAfter": {}}


def init(name, typ, val):
    return {"type": "InitializeVariable", "inputs": {"variables": [{"name": name, "type": typ, "value": val}]},
            "runAfter": {}}


def esc(x):
    """JSON-String-Literal (mit Anführungszeichen) eines beliebigen Werts, ohne Sonderfunktionen."""
    return "substring(string(createArray(%s)), 1, sub(length(string(createArray(%s))), 2))" % (x, x)


def lookup_map(src, key, val_expr):
    """Select, das 'key': value-Paare als JSON-Text baut; json(concat('{', join(..), '}')) ergibt ein Objekt."""
    return select(src, "@concat(%s, ':', %s)" % (esc("string(coalesce(item()?['%s'], ''))" % key), val_expr))


def obj_of(sel_name):
    return "@json(concat('{', join(body('%s'), ','), '}'))" % sel_name


def L(name):  # Listen-URI
    return "_api/web/lists/getbytitle('%s')" % name


NOW = "utcNow()"
TODAY = "outputs('Compose_Today')"
C = "outputs('Compose_Cfg')"


def cfg(k):
    return "%s?['%s']" % (C, k)


def dateonly(x):  # SharePoint-Datumsfeld (UTC) -> lokales Datum yyyy-MM-dd
    return "if(empty(%s), '', convertFromUtc(%s, '%s', 'yyyy-MM-dd'))" % (x, x, TZ)


def de(x):  # yyyy-MM-dd -> dd.MM.yyyy
    return "if(empty(%s), '', formatDateTime(%s, 'dd.MM.yyyy'))" % (x, x)


def spdate(x):  # yyyy-MM-dd -> Wert für ein Nur-Datum-Feld (Mittag UTC, damit kein Tageswechsel)
    return "if(empty(%s), null, concat(%s, 'T12:00:00Z'))" % (x, x)


# ================================================================= TÄGLICH
tmpT, fpT, dT = load(VT)
P = dT["properties"]
F = Flow(P["definition"]["actions"])
RUN_TPL = P["definition"]["actions"]["Run_script_from_SharePoint_library"]
EXCEL = RUN_TPL["inputs"]["parameters"]

INITS = seq([
    ("Initialize_variable_varDigest", init("varDigest", "array", [])),
    ("Initialize_variable_varOutbox", init("varOutbox", "array", [])),
    ("Initialize_variable_varImportNeu", init("varImportNeu", "integer", 0)),
    ("Initialize_variable_varAdmin", init("varAdmin", "string", "josias.assefaw@technoform.com")),
])
A = {}
# ---- Kopf
A["Get_Settings"] = F.http("GET", L("Settings") + "/items?$filter=Title eq 'Main'&$top=1")
A["Compose_Settings"] = compose("@first(body('Get_Settings')?['value'])")
SE = "outputs('Compose_Settings')"
A["Condition_Ausgeschaltet"] = cond("@not(equals(%s?['Enabled'], true))" % SE,
                                    {"Terminate_Ausgeschaltet": {"type": "Terminate", "runAfter": {},
                                                                 "inputs": {"runStatus": "Cancelled"}}})
A["Compose_Today"] = compose("@if(empty(%s?['SimDate']), convertFromUtc(utcNow(), '%s', 'yyyy-MM-dd'), "
                             "convertFromUtc(%s?['SimDate'], '%s', 'yyyy-MM-dd'))" % (SE, TZ, SE, TZ))
A["Compose_Cfg"] = compose({
    "lead": "@coalesce(%s?['LeadDays'], 40)" % SE,
    "intensive": "@coalesce(%s?['IntensiveDays'], 10)" % SE,
    "buffer": "@coalesce(%s?['QuarterBufferDays'], 40)" % SE,
    "domain": "@coalesce(%s?['AllowedMailDomain'], 'technoform.com')" % SE,
    "test": "@not(equals(%s?['TestMode'], false))" % SE,
    "testTo": "@coalesce(%s?['TestRecipient'], %s?['AdminMail'], '')" % (SE, SE),
    "people": "@coalesce(%s?['PeopleMail'], '')" % SE,
    "admin": "@coalesce(%s?['AdminMail'], %s?['TestRecipient'], '')" % (SE, SE),
    "doctor": "@coalesce(%s?['DoctorMail'], '')" % SE,
    "doctorContact": "@coalesce(%s?['DoctorContactHtml'], '')" % SE,
    "answerUrl": "@coalesce(%s?['AnswerFlowUrl'], '')" % SE,
    "shared": "@equals(%s?['SendFromPeopleMailbox'], true)" % SE,
    "minAfterInvite": "@coalesce(%s?['MinDaysAfterInvite'], 14)" % SE,
    "maxNew": "@coalesce(%s?['MaxNewPerDay'], 15)" % SE,
    "importReminder": "@coalesce(%s?['ImportReminderDays'], 95)" % SE,
    "deleteImport": "@not(equals(%s?['DeleteImportFile'], false))" % SE,
    "lastImport": "@coalesce(%s?['LastImportAt'], '')" % SE,
    "listUrl": SITE + "/Lists/Cases",
})
A["Get_Templates"] = F.http("GET", L("MailTemplates") + "/items?$select=Title,Subject,BodyHtml&$top=500")
A["Select_Tpl"] = lookup_map("@body('Get_Templates')?['value']", "Title",
                             "concat('{\"s\":', %s, ',\"b\":', %s, '}')" % (
                                 esc("string(coalesce(item()?['Subject'], ''))"),
                                 esc("string(coalesce(item()?['BodyHtml'], ''))")))
A["Compose_Tpl"] = compose(obj_of("Select_Tpl"))
A["Get_ExamTypes"] = F.http("GET", L("ExamTypes") + "/items?$select=Title,GCode,ExamName,OfferIntervalMonths,Active&$top=500")
A["Select_ExamNames"] = lookup_map("@body('Get_ExamTypes')?['value']", "Title",
                                   esc("string(coalesce(item()?['ExamName'], item()?['Title']))"))
A["Compose_ExamNames"] = compose(obj_of("Select_ExamNames"))
A["Get_Rules"] = F.http("GET", L("ExamRules") + "/items?$select=ExamCode,Area,ObligationType&$top=2000")
A["Get_Managers"] = F.http("GET", L("Managers") + "/items?$select=Title,ManagerName,ManagerMail&$top=500")
A["Select_Managers"] = lookup_map("@body('Get_Managers')?['value']", "Title",
                                  esc("concat(coalesce(item()?['ManagerName'], ''), ' ', coalesce(item()?['ManagerMail'], ''))"))
A["Compose_Managers"] = compose(obj_of("Select_Managers"))
A["Set_variable_varAdmin"] = {"type": "SetVariable", "runAfter": {},
                              "inputs": {"name": "varAdmin", "value": "@{if(empty(%s), 'josias.assefaw@technoform.com', %s)}"
                                         % ("outputs('Compose_Cfg')?['admin']", "outputs('Compose_Cfg')?['admin']")}}
KOPF = seq(list(A.items()))
A = dict(INITS)
A["Scope_Kopf"] = scope(KOPF)
A["Scope_Kopf"]["runAfter"] = {"Initialize_variable_varAdmin": S}
KOPF_ENDE = "Scope_Kopf"

TPL = "outputs('Compose_Tpl')"
EXN = "outputs('Compose_ExamNames')"


def exname(code):
    return "coalesce(%s?[%s], %s)" % (EXN, code, code)


def fill(key, part, reps, default):
    v = "%s?['%s']?['%s']" % (TPL, key, part)
    e = "if(empty(string(coalesce(%s, ''))), '%s', %s)" % (v, default.replace("'", "''"), v)
    for ph, val in reps:
        e = "replace(%s, '{%s}', string(%s))" % (e, ph, val)
    return e


def mail(to, key, reps, d_subj, d_body, ref, importance="Normal"):
    return append("varOutbox", {
        "to": "@{%s}" % to,
        "subject": "@{%s}" % fill(key, "s", reps, d_subj),
        "body": "@{%s}" % fill(key, "b", reps, d_body),
        "importance": importance,
        "ref": "@{%s}" % ref})


def digest(section, text):
    return append("varDigest", {"s": section, "t": text})


def merge_case(idexpr, body_obj_name):
    return F.http("POST", L("Cases") + "/items(@{%s})" % idexpr, body="@string(outputs('%s'))" % body_obj_name,
                  merge=True)


def merge_inline(idexpr, fields):
    """MERGE mit festen Feldern. fields: dict Name -> Ausdruck (ohne @) oder Python-Wert."""
    parts = []
    for k, v in fields.items():
        if isinstance(v, bool):
            parts.append('"%s": %s' % (k, "true" if v else "false"))
        elif v is None:
            parts.append('"%s": null' % k)
        elif isinstance(v, (int, float)):
            parts.append('"%s": %s' % (k, v))
        elif v.startswith("="):  # Ausdruck, als JSON-Literal einsetzen
            parts.append('"%s": @{%s}' % (k, esc(v[1:])))
        else:
            parts.append('"%s": "%s"' % (k, v))
    return F.http("POST", L("Cases") + "/items(@{%s})" % idexpr, body="{" + ", ".join(parts) + "}", merge=True)


# ---------------------------------------------------------------- Scope Import
RES = "outputs('Compose_Import_Result')"
ROW = "items('Apply_to_each_Row')"
FILE0 = "first(body('Filter_Import_xlsx'))"
imp_yes = {}
imp_yes["Select_ExamTypes_Cfg"] = select("@body('Get_ExamTypes')?['value']", {
    "title": "@item()?['Title']", "gcode": "@coalesce(item()?['GCode'], '')",
    "active": "@equals(item()?['Active'], true)", "intervalMonths": "@coalesce(item()?['OfferIntervalMonths'], 36)"})
imp_yes["Select_Rules_Cfg"] = select("@body('Get_Rules')?['value']", {
    "exam": "@coalesce(item()?['ExamCode'], '')", "area": "@coalesce(item()?['Area'], '*')",
    "type": "@coalesce(item()?['ObligationType'], '')"})
imp_yes["Compose_Script_Config"] = compose({
    "today": "@{%s}" % TODAY, "bufferDays": "@%s" % cfg("buffer"), "domain": "@%s" % cfg("domain"),
    "examTypes": "@body('Select_ExamTypes_Cfg')", "rules": "@body('Select_Rules_Cfg')"})
imp_yes["Get_Import_DriveItem"] = F.http(
    "GET", "_api/v2.0/drives/%s/root:/@{encodeUriComponent(%s?['FileLeafRef'])}?$select=id" % (EXCEL["drive"], FILE0))
run = copy.deepcopy(RUN_TPL)
run.pop("metadata", None)
run["inputs"]["parameters"]["file"] = "@body('Get_Import_DriveItem')?['id']"
run["inputs"]["parameters"]["ScriptParameters/configJson"] = "@{string(outputs('Compose_Script_Config'))}"
imp_yes["Run_script_VorsorgeImport"] = run
imp_yes["Compose_Import_Result"] = compose("@json(string(body('Run_script_VorsorgeImport')?['result']))")

# -- pro Zeile anlegen oder LastSeenAt setzen
STATUS_ACTION = ("if(equals(%s?['status'], 'Altfall'), 'Altfall prüfen', if(equals(%s?['status'], 'Regel fehlt'), "
                 "'Regel ergänzen', if(equals(%s?['status'], 'Datenfehler'), 'Daten korrigieren', 'Keine')))" % (ROW, ROW, ROW))
row_new = seq([
    ("Compose_New_Case", compose({
        "Title": "@%s?['key']" % ROW, "Email": "@%s?['email']" % ROW, "FirstName": "@%s?['firstName']" % ROW,
        "LastName": "@%s?['lastName']" % ROW, "Department": "@%s?['department']" % ROW,
        "Position": "@%s?['position']" % ROW, "CostCenter": "@%s?['costCenter']" % ROW,
        "ExamCode": "@%s?['examCode']" % ROW,
        "ValidUntil": "@%s" % spdate("%s?['validUntil']" % ROW),
        "LastOfferedAt": "@%s" % spdate("%s?['lastOfferedAt']" % ROW),
        "DueDate": "@%s" % spdate("%s?['dueDate']" % ROW),
        "LastSeenAt": "@utcNow()",
        "ObligationType": "@if(empty(%s?['obligationType']), null, %s?['obligationType'])" % (ROW, ROW),
        "RuleUsed": "@%s?['ruleUsed']" % ROW, "Status": "@%s?['status']" % ROW,
        "PeopleAction": "@%s" % STATUS_ACTION, "Note": "@%s?['note']" % ROW,
        "IsBatchLead": False, "ArchivedInPersonio": False})),
    ("Create_Case", F.http("POST", L("Cases") + "/items", body="@string(outputs('Compose_New_Case'))")),
    ("Set_CaseNumber", F.http("POST", L("Cases") + "/items(@{body('Create_Case')?['Id']})",
                             body="{\"CaseNumber\": \"V-@{formatNumber(body('Create_Case')?['Id'], '0000')}\"}",
                             merge=True)),
    ("Increment_varImportNeu", {"type": "IncrementVariable", "inputs": {"name": "varImportNeu", "value": 1},
                                "runAfter": {}}),
])
EX = "first(body('Filter_Existing'))"
row_acts = seq([
    ("Filter_Existing", query("@body('Get_Cases_All')?['value']", "@equals(item()?['Title'], %s?['key'])" % ROW)),
    ("Condition_Existing", cond("@greater(length(body('Filter_Existing')), 0)", seq([
        ("Set_LastSeen", F.http("POST", L("Cases") + "/items(@{%s?['Id']})" % EX,
                                body="{\"LastSeenAt\": \"@{utcNow()}\"}", merge=True)),
        ("Condition_Wieder_im_Export", cond("@equals(%s?['Status'], 'Nicht im Export')" % EX, {
            "Set_Wieder_im_Export": merge_inline("%s?['Id']" % EX, {
                "Status": "=if(empty(coalesce(%s?['History'], '')), 'Neu', %s?['History'])" % (EX, EX),
                "PeopleAction": "Keine", "History": ""})})),
        ("Condition_Neu_bewerten", cond("@and(contains(createArray('Regel fehlt', 'Datenfehler'), %s?['Status']), "
                                        "not(equals(%s?['Status'], %s?['status'])))" % (EX, EX, ROW), {
            "Set_Neu_bewertet": merge_inline("%s?['Id']" % EX, {
                "Status": "=%s?['status']" % ROW, "PeopleAction": "=%s" % STATUS_ACTION,
                "ObligationType": "=if(empty(%s?['obligationType']), null, %s?['obligationType'])" % (ROW, ROW),
                "RuleUsed": "=%s?['ruleUsed']" % ROW, "Note": "=%s?['note']" % ROW,
                "DueDate": "=%s" % spdate("%s?['dueDate']" % ROW)})}), ALL),
        ("Condition_Fallnummer_fehlt", cond("@empty(coalesce(%s?['CaseNumber'], ''))" % EX, {
            "Set_Fallnummer_nachtragen": F.http("POST", L("Cases") + "/items(@{%s?['Id']})" % EX,
                                                body="{\"CaseNumber\": \"V-@{formatNumber(%s?['Id'], '0000')}\"}" % EX,
                                                merge=True)}), ALL)]),
                                row_new)),
])
OPEN_ST = "@not(contains(createArray('Abgeschlossen', 'Abgelöst', 'Nicht im Export'), item()?['Status']))"
# -- Abgleich: Vorgänge, deren Schlüssel nicht mehr im Export steht
MI = "items('Apply_to_each_Missing')"
miss_acts = seq([
    ("Condition_Tombstone", cond(
        "@or(equals(%s?['Status'], 'Abgeschlossen'), and(equals(%s?['Status'], 'Abgelöst'), equals(string(coalesce(%s?['CertificateFileId'], '')), '')))"
        % (MI, MI, MI),
        {"Delete_Tombstone": F.http("DELETE", L("Cases") + "/items(@{%s?['Id']})" % MI, delete=True)},
        seq([("Condition_Offen", cond(
            "@not(or(equals(%s?['Status'], 'Abgelöst'), equals(%s?['Status'], 'Nicht im Export')))" % (MI, MI),
            seq([("Condition_Nachfolger", cond(
                "@contains(%s?['allPairs'], concat(%s?['Email'], '|', %s?['ExamCode']))" % (RES, MI, MI),
                {"Set_Abgeloest": merge_inline("%s?['Id']" % MI, {
                    "Status": "Abgelöst",
                    "PeopleAction": "=if(equals(string(coalesce(%s?['CertificateFileId'], '')), ''), 'Keine', 'Bescheinigung archivieren')" % MI,
                    "AnswerToken": ""})},
                {"Set_Nicht_im_Export": merge_inline("%s?['Id']" % MI, {
                    "Status": "Nicht im Export", "PeopleAction": "Fehlt im Export prüfen",
                    "History": "=%s?['Status']" % MI})}))])))]))),
])
# Excel Online hält nach dem Script eine Sperre (423) auf der Datei: ein Versuch, keine Wiederholungen, Fehler nur melden
_rec = F.http("POST", L("Import") + "/items(@{items('Apply_to_each_Import_File')?['Id']})/recycle()")
_rec["inputs"]["retryPolicy"] = {"type": "none"}
recycle = foreach("@body('Filter_Import_xlsx')", seq([
    ("Recycle_Import_File", _rec),
    ("Append_Digest_Recycle_spaeter", digest("Import", "@{concat('Die Exportdatei ', items('Apply_to_each_Import_File')?['FileLeafRef'], "
                                                       "' ist noch von Excel gesperrt und wird morgen gelöscht (das erneute Einlesen ändert nichts).')}"),
     ["Failed", "TimedOut"]),
]))
ok_acts = seq([
    ("Get_Cases_All", F.http("GET", L("Cases") + "/items?$select=Id,Title,Status,Email,ExamCode,CertificateFileId,CaseNumber,History&$top=5000")),
    ("Apply_to_each_Row", foreach("@%s?['rows']" % RES, row_acts)),
    ("Filter_Missing", query("@body('Get_Cases_All')?['value']", "@not(contains(%s?['allKeys'], item()?['Title']))" % RES)),
    ("Filter_Open_All", query("@body('Get_Cases_All')?['value']", OPEN_ST)),
    ("Filter_Missing_Open", query("@body('Filter_Missing')", OPEN_ST)),
    ("Condition_Abgleich_plausibel", cond(
        "@or(lessOrEquals(length(body('Filter_Missing_Open')), 5), lessOrEquals(mul(length(body('Filter_Missing_Open')), 100), "
        "mul(length(body('Filter_Open_All')), 30)))",
        {"Apply_to_each_Missing": foreach("@body('Filter_Missing')", miss_acts)},
        {"Append_Digest_Abgleich_gestoppt": digest("Fehler", "@{concat('Abgleich übersprungen: ', string(length(body('Filter_Missing_Open'))), "
                                                             "' von ', string(length(body('Filter_Open_All'))), ' offenen Vorgängen fehlen im Export. "
                                                             "Ist der Export vollständig (alle Abteilungen)? Neue Vorgänge wurden trotzdem angelegt.')}")})),
    ("Condition_Delete_Import", cond("@%s" % cfg("deleteImport"), {"Apply_to_each_Import_File": recycle})),
    ("Set_LastImportAt", F.http("POST", L("Settings") + "/items(@{%s?['Id']})" % SE,
                                body="{\"LastImportAt\": \"@{utcNow()}\"}", merge=True)),
    ("Append_Digest_Import", digest("Import", "@{concat('Export <b>', %s?['FileLeafRef'], '</b> eingelesen: ', "
                                              "string(%s?['rowsRead']), ' Personen, ', string(variables('varImportNeu')), "
                                              "' neue Vorgänge, ', string(%s?['skippedBeyondCutoff']), "
                                              "' Untersuchungen später fällig (kommen mit dem nächsten Export).', "
                                              "if(empty(%s?['messages']), '', concat('<br>Hinweise:<br>', join(%s?['messages'], '<br>'))))}"
                                   % (FILE0, RES, RES, RES, RES))),
])
imp_yes["Condition_Import_ok"] = cond(
    "@equals(%s?['ok'], true)" % RES, ok_acts,
    {"Append_Digest_Import_Fehler": digest("Fehler", "@{concat('Der Export <b>', %s?['FileLeafRef'], "
                                                     "'</b> konnte nicht eingelesen werden. Die Datei bleibt liegen. ', "
                                                     "join(coalesce(%s?['messages'], createArray()), '<br>'))}" % (FILE0, RES))})
imp_yes = seq(list(imp_yes.items()))
# Rename foreach in recycle: Name des Foreach steht im Schlüssel "Apply_to_each_Import_File"
S_IMPORT = seq([
    ("Get_Import_Files", F.http("GET", L("Import") + "/items?$select=Id,FileLeafRef,FileDirRef,Created&$filter=FSObjType eq 0"
                                                     "&$orderby=Created desc&$top=20")),
    ("Filter_Import_xlsx", query("@body('Get_Import_Files')?['value']",
                                 "@and(endsWith(toLower(item()?['FileLeafRef']), '.xlsx'), "
                                 "not(startsWith(item()?['FileLeafRef'], '~$')), "
                                 "not(equals(toLower(item()?['FileLeafRef']), 'vorlage.xlsx')), "
                                 "endsWith(toLower(item()?['FileDirRef']), '/import'))")),
    ("Condition_Import_vorhanden", cond("@greater(length(body('Filter_Import_xlsx')), 0)", imp_yes)),
])

# ---------------------------------------------------------------- Scope Bescheinigungen
CF = "items('Apply_to_each_Cert')"
CB = "items('Apply_to_each_Cert_Case')"
cert_assign = seq([
    ("Apply_to_each_Cert_Case", foreach("@body('Filter_Cert_Batch')", {
        "Set_Bescheinigung_da": merge_inline("%s?['Id']" % CB, {
            "Status": "Bescheinigung da", "CertificateAt": "=utcNow()",
            "CertificateFileId": "=%s?['Id']" % CF, "PeopleAction": "Bescheinigung archivieren"})})),
    ("Append_Digest_Cert", digest("Bescheinigungen", "@{concat('<b>', %s?['FileLeafRef'], '</b> zugeordnet zu ', "
                                                     "join(body('Select_Cert_Numbers'), ', '))}" % CF)),
])
cert_assign = dict(seq([("Select_Cert_Numbers", select("@body('Filter_Cert_Batch')", "@item()?['CaseNumber']"))]),
                   **cert_assign)
cert_assign["Apply_to_each_Cert_Case"]["runAfter"] = {"Select_Cert_Numbers": S}
cert_inner = seq([
    ("Filter_Cert_Batch", query("@body('Get_Cases_Cert')?['value']",
                                "@and(not(empty(coalesce(item()?['BatchNumber'], ''))), "
                                "contains(toUpper(%s?['FileLeafRef']), toUpper(item()?['BatchNumber'])), "
                                "not(contains(createArray('Abgeschlossen', 'Abgelöst', 'Bescheinigung da'), item()?['Status'])))" % CF)),
    ("Filter_Cert_Batch_Done", query("@body('Get_Cases_Cert')?['value']",
                                     "@and(not(empty(coalesce(item()?['BatchNumber'], ''))), "
                                     "contains(toUpper(%s?['FileLeafRef']), toUpper(item()?['BatchNumber'])), "
                                     "equals(item()?['Status'], 'Bescheinigung da'))" % CF)),
    ("Condition_Cert_Treffer", cond("@greater(length(body('Filter_Cert_Batch')), 0)", cert_assign,
                                    {"Condition_Cert_weitere": cond("@greater(length(body('Filter_Cert_Batch_Done')), 0)",
                                        {"Append_Digest_Cert_weitere": digest(
                                            "Bescheinigungen", "@{concat('<b>', %s?['FileLeafRef'], '</b>: Zu dieser Nummer ist schon eine "
                                                               "Bescheinigung zugeordnet. Bitte diese weitere Datei selbst in Personio ablegen "
                                                               "und danach aus Certificates löschen.')}" % CF)},
                                        {"Append_Digest_Cert_offen": digest(
                                        "Bescheinigungen", "@{concat('<b>', %s?['FileLeafRef'], '</b> liegt ohne erkennbare "
                                                           "Vorgangsnummer in Certificates. Bitte so umbenennen, dass die "
                                                           "Nummer aus der Einladung drinsteht (z. B. V-0042).')}" % CF)})})),
])
cert_acts = seq([
    ("Filter_Cert_Known", query("@body('Get_Cases_Cert')?['value']",
                                "@equals(string(coalesce(item()?['CertificateFileId'], '')), string(%s?['Id']))" % CF)),
    ("Condition_Cert_neu", cond("@equals(length(body('Filter_Cert_Known')), 0)", cert_inner)),
])
S_CERT = seq([
    ("Get_Cert_Files", F.http("GET", L("Certificates") + "/items?$select=Id,FileLeafRef&$filter=FSObjType eq 0&$top=500")),
    ("Get_Cases_Cert", F.http("GET", L("Cases") + "/items?$select=Id,CaseNumber,BatchNumber,Status,CertificateFileId&$top=5000")),
    ("Apply_to_each_Cert", foreach("@body('Get_Cert_Files')?['value']", cert_acts)),
])

# ---------------------------------------------------------------- Scope Abschließen
CL = "items('Apply_to_each_Close')"
close_acts = seq([
    ("Filter_Close_Andere", query("@body('Get_Cases_Close_All')?['value']",
                                  "@and(equals(string(coalesce(item()?['CertificateFileId'], '')), string(coalesce(%s?['CertificateFileId'], ''))), "
                                  "not(equals(item()?['Id'], %s?['Id'])), not(equals(item()?['Status'], 'Abgeschlossen')), "
                                  "not(equals(item()?['ArchivedInPersonio'], true)))" % (CL, CL))),
    ("Condition_Close_Datei", cond("@and(not(equals(string(coalesce(%s?['CertificateFileId'], '')), '')), "
                                   "equals(length(body('Filter_Close_Andere')), 0))" % CL, seq([
        ("Get_Cert_Exists", F.http("GET", L("Certificates") + "/items?$select=Id&$filter=Id eq @{%s?['CertificateFileId']}" % CL)),
        ("Condition_Cert_Exists", cond("@greater(length(body('Get_Cert_Exists')?['value']), 0)", {
            "Delete_Certificate": F.http("DELETE", L("Certificates") + "/items(@{%s?['CertificateFileId']})" % CL, delete=True)}))]))),
    ("Set_Grabstein", merge_inline("%s?['Id']" % CL, {
        "Email": "", "FirstName": "", "LastName": "", "Department": "", "Position": "", "CostCenter": "",
        "Note": "", "History": "", "AnswerToken": "", "CertificateFileId": None,
        "Status": "Abgeschlossen", "PeopleAction": "Keine", "ClosedAt": "=utcNow()"}), S),
    ("Append_Digest_Close", digest("Abgeschlossen", "@{%s?['CaseNumber']}" % CL), S),
    ("Append_Digest_Close_Fehler", digest("Fehler", "@{concat(%s?['CaseNumber'], ': Abschließen fehlgeschlagen, Bescheinigung "
                                                    "bitte prüfen. Der Vorgang bleibt offen und wird morgen erneut versucht.')}" % CL), FAIL),
])
close_acts["Append_Digest_Close_Fehler"]["runAfter"] = {"Condition_Close_Datei": FAIL}
# DELETE-Methode: parameters/method "DELETE"
S_CLOSE = seq([
    ("Get_To_Close", F.http("GET", L("Cases") + "/items?$select=Id,CaseNumber,CertificateFileId,Status"
                                                "&$filter=ArchivedInPersonio eq 1&$top=5000")),
    ("Get_Cases_Close_All", F.http("GET", L("Cases") + "/items?$select=Id,CertificateFileId,Status,ArchivedInPersonio&$top=5000")),
    ("Filter_To_Close", query("@body('Get_To_Close')?['value']", "@not(equals(item()?['Status'], 'Abgeschlossen'))")),
    ("Apply_to_each_Close", foreach("@body('Filter_To_Close')", close_acts)),
])
# Tombstone löschen ebenfalls per DELETE
for k in ("Delete_Tombstone",):
    pass

# ---------------------------------------------------------------- Scope Fristen
O = "body('Select_Open')"
LEAD = "addDays(%s, int(%s), 'yyyy-MM-dd')" % (TODAY, cfg("lead"))
INTENS = "addDays(%s, int(%s), 'yyyy-MM-dd')" % (TODAY, cfg("intensive"))
BTN_STYLE = ("display:inline-block;padding:10px 18px;margin:4px 8px 4px 0;border-radius:6px;"
             "text-decoration:none;font-weight:bold;color:#ffffff;background:")


def buttons(token):
    base = "concat(%s, '&t=', %s, '&a=" % (cfg("answerUrl"), token)
    return ("concat('<p><a href=\"', %sja'), '\" style=\"%s#171496\">Ja, ich möchte teilnehmen</a>"
            "<a href=\"', %snein'), '\" style=\"%s#6b6b6b\">Nein, danke</a></p>')"
            % (base, BTN_STYLE, base, BTN_STYLE))


def examlist(arr):  # arr: Ausdruck einer Liste offener Fälle (Select_Open-Form)
    return arr


def reps_common(first, last, exams_html, due, no, batch, extra=()):
    return [("FirstName", first), ("LastName", last), ("ExamList", exams_html), ("DueDate", due),
            ("CaseNumber", no), ("BatchNumber", batch), ("DoctorContact", cfg("doctorContact")),
            ("Link", cfg("listUrl"))] + list(extra)


sel_open = select("@body('Get_Open')?['value']", {
    "id": "@item()?['Id']", "email": "@coalesce(item()?['Email'], '')", "first": "@coalesce(item()?['FirstName'], '')",
    "last": "@coalesce(item()?['LastName'], '')", "dept": "@coalesce(item()?['Department'], '')",
    "exam": "@coalesce(item()?['ExamCode'], '')", "type": "@coalesce(item()?['ObligationType'], '')",
    "status": "@coalesce(item()?['Status'], '')", "no": "@coalesce(item()?['CaseNumber'], '')",
    "batch": "@coalesce(item()?['BatchNumber'], item()?['CaseNumber'], '')",
    "lead": "@equals(item()?['IsBatchLead'], true)",
    "due": "@%s" % dateonly("item()?['DueDate']"),
    "invited": "@%s" % dateonly("item()?['InvitedAt']"),
    "offered": "@%s" % dateonly("item()?['OfferSentAt']"),
    "doctorInf": "@%s" % dateonly("item()?['DoctorInformedAt']"),
    "employeeInf": "@%s" % dateonly("item()?['EmployeeInformedAt']"),
    "intensive": "@%s" % dateonly("item()?['IntensiveAt']"),
    "overdue": "@%s" % dateonly("item()?['OverdueAt']"),
    "traffic": "@coalesce(item()?['Traffic'], '')"})


def li(x):
    return ("concat('<li>', %s, ' – fällig bis ', %s, ' (', %s?['no'], ')</li>')"
            % (exname("%s?['exam']" % x), de("%s?['due']" % x), x))


# -- Regel 1a: Angebote starten
OF = "items('Apply_to_each_Offer')"
offer_acts = seq([
    ("Compose_Offer_Token", compose("@guid()")),
    ("Set_Angebot_gesendet", merge_inline("%s?['id']" % OF, {
        "Status": "Angebot gesendet", "OfferSentAt": "=utcNow()", "AnswerToken": "=outputs('Compose_Offer_Token')",
        "BatchNumber": "=%s?['no']" % OF})),
    ("Append_Mail_Offer", mail("%s?['email']" % OF, "OFFER",
                               reps_common("%s?['first']" % OF, "%s?['last']" % OF,
                                           "concat('<ul>', %s, '</ul>')" % li(OF), de("%s?['due']" % OF),
                                           "%s?['no']" % OF, "%s?['no']" % OF,
                                           [("Buttons", buttons("outputs('Compose_Offer_Token')"))]),
                               "Angebot zur arbeitsmedizinischen Vorsorge",
                               "<p>Guten Tag {FirstName} {LastName},</p><p>für Sie steht folgende arbeitsmedizinische "
                               "Vorsorge an:</p>{ExamList}<p>Die Teilnahme ist freiwillig. Bitte teilen Sie uns mit, ob "
                               "Sie das Angebot wahrnehmen möchten:</p>{Buttons}<p>Viele Grüße<br>Ihr People-Team</p>",
                               "%s?['no']" % OF)),
])
# Buttons anhängen, falls die Vorlage keinen {Buttons}-Platzhalter hat
offer_acts["Append_Mail_Offer"]["inputs"]["value"]["body"] = (
    offer_acts["Append_Mail_Offer"]["inputs"]["value"]["body"]
    + "@{if(contains(coalesce(%s?['OFFER']?['b'], '{Buttons}'), '{Buttons}'), '', %s)}"
    % (TPL, buttons("outputs('Compose_Offer_Token')")))

# -- Regel 1b: Pflicht-Einladungen, gebündelt pro Person
EM = "items('Apply_to_each_Invite_Person')"
BI = "items('Apply_to_each_Invite_Case')"
LEADC = "first(body('Filter_Invite_Person'))"
invite_acts = seq([
    ("Filter_Invite_Person", query("@body('Filter_Start_Pflicht')", "@equals(item()?['email'], %s)" % EM)),
    ("Select_Invite_List", select("@body('Filter_Invite_Person')", "@%s" % li("item()"))),
    ("Apply_to_each_Invite_Case", foreach("@body('Filter_Invite_Person')", {
        "Set_Eingeladen": merge_inline("%s?['id']" % BI, {
            "Status": "Eingeladen", "InvitedAt": "=utcNow()", "BatchNumber": "=%s?['no']" % LEADC,
            "IsBatchLead": "=equals(%s?['id'], %s?['id'])" % (BI, LEADC)})})),
    ("Append_Mail_Invite_Employee", mail(EM, "INVITE_EMPLOYEE",
                                         reps_common("%s?['first']" % LEADC, "%s?['last']" % LEADC,
                                                     "concat('<ul>', join(body('Select_Invite_List'), ''), '</ul>')",
                                                     de("%s?['due']" % LEADC), "%s?['no']" % LEADC, "%s?['no']" % LEADC),
                                         "Einladung zur arbeitsmedizinischen Vorsorge",
                                         "<p>Guten Tag {FirstName} {LastName},</p><p>für Sie steht folgende "
                                         "Pflichtvorsorge an:</p>{ExamList}<p>Bitte vereinbaren Sie einen Termin beim "
                                         "Betriebsarzt:</p><p>{DoctorContact}</p><p>Viele Grüße<br>Ihr People-Team</p>",
                                         "%s?['no']" % LEADC)),
    ("Append_Mail_Invite_Doctor", mail(cfg("doctor"), "INVITE_DOCTOR",
                                       reps_common("%s?['first']" % LEADC, "%s?['last']" % LEADC,
                                                   "concat('<ul>', join(body('Select_Invite_List'), ''), '</ul>')",
                                                   de("%s?['due']" % LEADC), "%s?['no']" % LEADC, "%s?['no']" % LEADC),
                                       "Vorsorge {BatchNumber}: {FirstName} {LastName}",
                                       "<p>Guten Tag,</p><p>bei uns steht für {FirstName} {LastName} folgende "
                                       "Vorsorge an:</p>{ExamList}<p>Bitte laden Sie die Bescheinigung mit der Nummer "
                                       "<b>{BatchNumber}</b> im Dateinamen hoch.</p><p>Viele Grüße<br>People-Team</p>",
                                       "%s?['no']" % LEADC)),
])

# -- Regel 2: Zusage -> Arzt informieren und Mitarbeitende mit Kontakt
ZU = "items('Apply_to_each_Zugesagt')"
zu_acts = seq([
    ("Set_Informiert", merge_inline("%s?['id']" % ZU, {"DoctorInformedAt": "=utcNow()", "EmployeeInformedAt": "=utcNow()"})),
    ("Append_Mail_Doctor_Yes", mail(cfg("doctor"), "DOCTOR_OFFER_YES",
                                    reps_common("%s?['first']" % ZU, "%s?['last']" % ZU,
                                                "concat('<ul>', %s, '</ul>')" % li(ZU), de("%s?['due']" % ZU),
                                                "%s?['no']" % ZU, "%s?['batch']" % ZU),
                                    "Angebotsvorsorge {BatchNumber}: {FirstName} {LastName}",
                                    "<p>Guten Tag,</p><p>{FirstName} {LastName} möchte folgende Angebotsvorsorge "
                                    "wahrnehmen:</p>{ExamList}<p>Bitte laden Sie die Bescheinigung mit der Nummer "
                                    "<b>{BatchNumber}</b> im Dateinamen hoch.</p><p>Viele Grüße<br>People-Team</p>",
                                    "%s?['no']" % ZU)),
    ("Append_Mail_Employee_Yes", mail("%s?['email']" % ZU, "EMPLOYEE_OFFER_YES",
                                      reps_common("%s?['first']" % ZU, "%s?['last']" % ZU,
                                                  "concat('<ul>', %s, '</ul>')" % li(ZU), de("%s?['due']" % ZU),
                                                  "%s?['no']" % ZU, "%s?['batch']" % ZU),
                                      "Ihre arbeitsmedizinische Vorsorge",
                                      "<p>Guten Tag {FirstName} {LastName},</p><p>danke für Ihre Zusage. Bitte "
                                      "vereinbaren Sie einen Termin beim Betriebsarzt:</p><p>{DoctorContact}</p>"
                                      "{ExamList}<p>Viele Grüße<br>Ihr People-Team</p>", "%s?['no']" % ZU)),
])

# -- Regel 3: Intensivphase
IN = "items('Apply_to_each_Intensive')"
IB = "items('Apply_to_each_Intensive_Case')"
int_offer = seq([
    ("Compose_Intensive_Token", compose("@guid()")),
    ("Set_Intensive_Offer", merge_inline("%s?['id']" % IN, {"IntensiveAt": "=utcNow()",
                                                             "AnswerToken": "=outputs('Compose_Intensive_Token')"})),
    ("Append_Mail_Intensive_Offer", mail("%s?['email']" % IN, "INTENSIVE_OFFER",
                                         reps_common("%s?['first']" % IN, "%s?['last']" % IN,
                                                     "concat('<ul>', %s, '</ul>')" % li(IN), de("%s?['due']" % IN),
                                                     "%s?['no']" % IN, "%s?['batch']" % IN,
                                                     [("Buttons", buttons("outputs('Compose_Intensive_Token')")),
                                                      ("FirstMailDate", de("%s?['offered']" % IN))]),
                                         "Dringend: Ihre Rückmeldung zur arbeitsmedizinischen Vorsorge",
                                         "<p>Guten Tag {FirstName} {LastName},</p><p><b>Diese Nachricht ersetzt unsere "
                                         "Mail vom {FirstMailDate}.</b> Wir haben noch keine Rückmeldung von Ihnen. Die "
                                         "Vorsorge ist bis <b>{DueDate}</b> fällig:</p>{ExamList}<p>Bitte antworten Sie "
                                         "jetzt. Die Knöpfe in der früheren Mail gelten nicht mehr.</p>{Buttons}"
                                         "<p>Viele Grüße<br>Ihr People-Team</p>", "%s?['no']" % IN, "High")),
])
int_offer["Append_Mail_Intensive_Offer"]["inputs"]["value"]["body"] += (
    "@{if(contains(coalesce(%s?['INTENSIVE_OFFER']?['b'], '{Buttons}'), '{Buttons}'), '', %s)}"
    % (TPL, buttons("outputs('Compose_Intensive_Token')")))
int_other = seq([
    ("Filter_Intensive_Batch", query("@%s" % O, "@and(equals(item()?['batch'], %s?['batch']), "
                                                 "contains(createArray('Eingeladen', 'Zugesagt'), item()?['status']), "
                                                 "empty(item()?['intensive']))" % IN)),
    ("Select_Intensive_List", select("@body('Filter_Intensive_Batch')", "@%s" % li("item()"))),
    ("Apply_to_each_Intensive_Case", foreach("@body('Filter_Intensive_Batch')", {
        "Set_Intensive": merge_inline("%s?['id']" % IB, {"IntensiveAt": "=utcNow()"})})),
    ("Append_Mail_Intensive", mail("%s?['email']" % IN, "INTENSIVE",
                                   reps_common("%s?['first']" % IN, "%s?['last']" % IN,
                                               "concat('<ul>', join(body('Select_Intensive_List'), ''), '</ul>')",
                                               de("%s?['due']" % IN), "%s?['no']" % IN, "%s?['batch']" % IN),
                                   "Dringend: Ihre arbeitsmedizinische Vorsorge ist bald fällig",
                                   "<p>Guten Tag {FirstName} {LastName},</p><p>für folgende Vorsorge liegt uns noch "
                                   "keine Bescheinigung vor. Sie ist bis <b>{DueDate}</b> fällig:</p>{ExamList}"
                                   "<p>Bitte vereinbaren Sie jetzt einen Termin beim Betriebsarzt:</p><p>{DoctorContact}"
                                   "</p><p>Haben Sie den Termin schon wahrgenommen, ist diese Mail erledigt.</p>"
                                   "<p>Viele Grüße<br>Ihr People-Team</p>", "%s?['no']" % IN, "High")),
])
int_acts = seq([("Condition_Intensive_Angebot", cond("@equals(%s?['status'], 'Angebot gesendet')" % IN,
                                                     int_offer, int_other))])

# -- Regel 4: Fälligkeit überschritten
NA = "items('Apply_to_each_No_Answer')"
VS = "items('Apply_to_each_Violation')"
ZO = "items('Apply_to_each_Zugesagt_Overdue')"
MGR = "coalesce(outputs('Compose_Managers')?[%s?['dept']], '')"
noans_acts = seq([
    ("Set_Keine_Antwort", merge_inline("%s?['id']" % NA, {
        "Status": "Keine Antwort", "OfferAnswer": "Keine Antwort", "PeopleAction": "Personio aktualisieren",
        "AnswerToken": ""})),
    ("Append_Digest_No_Answer", digest("Angebote ohne Antwort (zählt als Nein, bitte in Personio eintragen)",
                                       "@{concat(%s?['no'], ': ', %s?['first'], ' ', %s?['last'], ', ', %s)}"
                                       % (NA, NA, NA, exname("%s?['exam']" % NA)))),
])
viol_acts = seq([
    ("Set_Ueberfaellig", merge_inline("%s?['id']" % VS, {
        "Status": "Überfällig prüfen", "OverdueAt": "=utcNow()", "PeopleAction": "Überfälligkeit prüfen"})),
    ("Append_Digest_Violation", digest("VERSTOSS: Pflichtvorsorge überschritten",
                                       "@{concat(%s?['no'], ': ', %s?['first'], ' ', %s?['last'], ', ', %s, ', fällig ', %s, "
                                       "', ', %s?['dept'], ' – Führungskraft: ', if(empty(%s), 'nicht hinterlegt (Liste Managers)', %s))}"
                                       % (VS, VS, VS, exname("%s?['exam']" % VS), de("%s?['due']" % VS), VS,
                                          MGR % VS, MGR % VS))),
])
zo_acts = seq([
    ("Set_Zugesagt_Overdue", merge_inline("%s?['id']" % ZO, {"OverdueAt": "=utcNow()"})),
    ("Append_Digest_Zugesagt_Overdue", digest("Angebot angenommen, Frist vorbei, noch keine Bescheinigung (nur zur Info)",
                                              "@{concat(%s?['no'], ': ', %s?['first'], ' ', %s?['last'], ', ', %s)}"
                                              % (ZO, ZO, ZO, exname("%s?['exam']" % ZO)))),
])

# -- Ampel
TR = "items('Apply_to_each_Traffic')"
TRAFFIC = ("if(less(item()?['due'], %s), 'Überfällig', if(lessOrEquals(item()?['due'], %s), "
           "'Rot', if(lessOrEquals(item()?['due'], %s), 'Orange', 'Grün')))" % (TODAY, INTENS, LEAD))

S_FRIST = seq([
    ("Get_Open", F.http("GET", L("Cases") + "/items?$select=Id,Email,FirstName,LastName,Department,ExamCode,"
                                            "ObligationType,Status,CaseNumber,BatchNumber,IsBatchLead,DueDate,InvitedAt,"
                                            "OfferSentAt,DoctorInformedAt,EmployeeInformedAt,IntensiveAt,OverdueAt,Traffic"
                                            "&$top=5000")),
    ("Select_Open", sel_open),
    # Regel 1
    ("Filter_Neu_ueberfaellig", query("@%s" % O, "@and(equals(item()?['status'], 'Neu'), not(empty(item()?['due'])), "
                                                 "less(item()?['due'], %s))" % TODAY)),
    ("Apply_to_each_Neu_ueberfaellig", foreach("@body('Filter_Neu_ueberfaellig')", {
        "Set_Altfall": merge_inline("items('Apply_to_each_Neu_ueberfaellig')?['id']",
                                    {"Status": "Altfall", "PeopleAction": "Altfall prüfen"})})),
    ("Filter_Start", query("@%s" % O, "@and(equals(item()?['status'], 'Neu'), not(empty(item()?['due'])), "
                                      "contains(createArray('Pflicht', 'Angebot'), item()?['type']), "
                                      "greaterOrEquals(item()?['due'], %s), lessOrEquals(item()?['due'], %s))" % (TODAY, LEAD))),
    ("Compose_Start_Limit", compose("@take(sort(body('Filter_Start'), 'due'), int(%s))" % cfg("maxNew"))),
    ("Filter_Start_Angebot", query("@outputs('Compose_Start_Limit')", "@equals(item()?['type'], 'Angebot')")),
    ("Apply_to_each_Offer", foreach("@body('Filter_Start_Angebot')", offer_acts)),
    ("Filter_Start_Pflicht", query("@outputs('Compose_Start_Limit')", "@equals(item()?['type'], 'Pflicht')")),
    ("Select_Invite_Emails", select("@body('Filter_Start_Pflicht')", "@item()?['email']")),
    ("Apply_to_each_Invite_Person", foreach("@union(body('Select_Invite_Emails'), body('Select_Invite_Emails'))",
                                            invite_acts)),
    # Regel 2
    ("Filter_Zugesagt_neu", query("@%s" % O, "@and(equals(item()?['status'], 'Zugesagt'), empty(item()?['doctorInf']))")),
    ("Apply_to_each_Zugesagt", foreach("@body('Filter_Zugesagt_neu')", zu_acts)),
    # Regel 3 (Liste nach Regel 1/2 neu bewerten: Statuswechsel aus diesem Lauf gelten erst morgen)
    ("Filter_Intensive", query("@%s" % O, "@and(empty(item()?['intensive']), not(empty(item()?['due'])), "
                                          "lessOrEquals(item()?['due'], %s), greaterOrEquals(item()?['due'], %s), "
                                          "lessOrEquals(addDays(if(empty(item()?['invited']), if(empty(item()?['offered']), '9999-01-01', "
                                          "item()?['offered']), item()?['invited']), 7, 'yyyy-MM-dd'), %s), "
                                          "or(equals(item()?['status'], 'Angebot gesendet'), "
                                          "and(equals(item()?['status'], 'Zugesagt'), not(empty(item()?['doctorInf'])), "
                                          "lessOrEquals(addDays(if(empty(item()?['doctorInf']), '9999-01-01', item()?['doctorInf']), 7, 'yyyy-MM-dd'), %s)), "
                                          "and(equals(item()?['status'], 'Eingeladen'), item()?['lead'])))" % (INTENS, TODAY, TODAY, TODAY))),
    ("Apply_to_each_Intensive", foreach("@body('Filter_Intensive')", int_acts)),
    # Regel 4
    ("Filter_No_Answer", query("@%s" % O, "@and(equals(item()?['status'], 'Angebot gesendet'), not(empty(item()?['due'])), "
                                          "less(item()?['due'], %s))" % TODAY)),
    ("Apply_to_each_No_Answer", foreach("@body('Filter_No_Answer')", noans_acts)),
    ("Filter_Violation", query("@%s" % O, "@and(equals(item()?['status'], 'Eingeladen'), equals(item()?['type'], 'Pflicht'), "
                                          "not(empty(item()?['due'])), less(item()?['due'], %s), "
                                          "less(addDays(if(empty(item()?['invited']), '1900-01-01', item()?['invited']), int(%s), 'yyyy-MM-dd'), %s))"
                                          % (TODAY, cfg("minAfterInvite"), TODAY))),
    ("Apply_to_each_Violation", foreach("@body('Filter_Violation')", viol_acts)),
    ("Filter_Zugesagt_Overdue", query("@%s" % O, "@and(equals(item()?['status'], 'Zugesagt'), empty(item()?['overdue']), "
                                                 "not(empty(item()?['due'])), less(item()?['due'], %s))" % TODAY)),
    ("Apply_to_each_Zugesagt_Overdue", foreach("@body('Filter_Zugesagt_Overdue')", zo_acts)),
    # Ampel
    ("Select_Traffic", select("@%s" % O, {"id": "@item()?['id']", "old": "@item()?['traffic']",
                                         "status": "@item()?['status']",
                                         "new": "@if(empty(item()?['due']), '', %s)" % TRAFFIC})),
    ("Filter_Traffic", query("@body('Select_Traffic')", "@and(not(empty(item()?['new'])), not(equals(item()?['new'], item()?['old'])), "
                                                       "contains(createArray('Neu', 'Altfall', 'Regel fehlt', 'Datenfehler', 'Angebot gesendet', 'Zugesagt', 'Eingeladen', 'Überfällig prüfen'), item()?['status']))")),
    ("Apply_to_each_Traffic", foreach("@body('Filter_Traffic')", {
        "Set_Traffic": merge_inline("%s?['id']" % TR, {"Traffic": "=%s?['new']" % TR})})),
])

# Regeln unabhängig voneinander: ein Fehler in einer Regel stoppt die folgenden nicht
for n, x in S_FRIST.items():
    if n not in ("Get_Open", "Select_Open"):
        x["runAfter"] = {k: ALL for k in x["runAfter"]}

# ---------------------------------------------------------------- Scope Senden
OB = "items('Apply_to_each_Mail')"
TO = "if(%s, %s, %s?['to'])" % (cfg("test"), cfg("testTo"), OB)
SUBJ = "concat(if(%s, concat('[TEST an ', %s?['to'], '] '), ''), %s?['subject'])" % (cfg("test"), OB, OB)
shared_tpl = F.tpl["SharedMailboxSendEmailV2"]
own_tpl = F.tpl["SendEmailV2"]


def send_shared(to, subj, body, imp):
    a = F.conn("SharedMailboxSendEmailV2", {"emailMessage/MailboxAddress": "@{%s}" % cfg("people"),
                                            "emailMessage/To": to, "emailMessage/Subject": subj,
                                            "emailMessage/Body": body, "emailMessage/Importance": imp})
    return a


def send_own(to, subj, body, imp):
    return F.conn("SendEmailV2", {"emailMessage/To": to, "emailMessage/Subject": subj, "emailMessage/Body": body,
                                  "emailMessage/Importance": imp})


mail_acts = seq([
    ("Condition_Mail_leer", cond("@empty(trim(string(%s)))" % TO,
                                 {"Append_Digest_Mail_leer": digest("Fehler", "@{concat('Keine Empfängeradresse für ', "
                                                                              "%s?['ref'], ': ', %s?['subject'])}" % (OB, OB))},
                                 seq([("Condition_Shared", cond("@%s" % cfg("shared"),
                                                                {"Send_Shared": send_shared("@{%s}" % TO, "@{%s}" % SUBJ,
                                                                                            "@{%s?['body']}" % OB,
                                                                                            "@{%s?['importance']}" % OB)},
                                                                {"Send_Own": send_own("@{%s}" % TO, "@{%s}" % SUBJ,
                                                                                      "@{%s?['body']}" % OB,
                                                                                      "@{%s?['importance']}" % OB)}))]))),
    ("Append_Digest_Mail_Fehler", digest("Fehler", "@{concat('Mail konnte nicht gesendet werden (', %s?['ref'], ', an ', "
                                                   "%s?['to'], '): ', %s?['subject'])}" % (OB, OB, OB)), FAIL),
])
S_SEND = seq([("Apply_to_each_Mail", foreach("@variables('varOutbox')", mail_acts))])

# ---------------------------------------------------------------- Scope Tagesmail
ACTIONS = ["Altfall prüfen", "Regel ergänzen", "Daten korrigieren", "Personio aktualisieren", "Überfälligkeit prüfen",
           "Bescheinigung archivieren", "Bescheinigung zuordnen", "Fehlt im Export prüfen"]
J = "concat('|', join(body('Select_Actions'), '||'), '|')"
cnt = ["if(greater(length(split(%s, '|%s|')), 1), concat('<li>%s: <b>', string(sub(length(split(%s, '|%s|')), 1)), '</b></li>'), '')"
       % (J, a, a, J, a) for a in ACTIONS]
SECTIONS = ["Fehler", "VERSTOSS: Pflichtvorsorge überschritten", "Import", "Bescheinigungen",
            "Angebote ohne Antwort (zählt als Nein, bitte in Personio eintragen)",
            "Angebot angenommen, Frist vorbei, noch keine Bescheinigung (nur zur Info)", "Abgeschlossen"]
sec_parts = []
for i, s in enumerate(SECTIONS):
    sec_parts.append("if(empty(body('Filter_Digest_%d')), '', concat('<h3>%s</h3><ul><li>', join(body('Select_Digest_%d'), "
                     "'</li><li>'), '</li></ul>'))" % (i, s, i))
dig = []
dig.append(("Get_Actions", F.http("GET", L("Cases") + "/items?$select=PeopleAction&$filter=PeopleAction ne 'Keine'&$top=5000")))
dig.append(("Select_Actions", select("@body('Get_Actions')?['value']", "@coalesce(item()?['PeopleAction'], '')")))
for i, s in enumerate(SECTIONS):
    dig.append(("Filter_Digest_%d" % i, query("@variables('varDigest')", "@equals(item()?['s'], '%s')" % s)))
    dig.append(("Select_Digest_%d" % i, select("@body('Filter_Digest_%d')" % i, "@item()?['t']")))
dig.append(("Compose_Import_Reminder", compose(
    "@if(or(empty(%s), less(%s, addDays(utcNow(), mul(-1, int(%s))))), concat('<p><b>Bitte den aktuellen Personio-Export in die "
    "Bibliothek Import hochladen.</b> Letzter Import: ', if(empty(%s), 'noch nie', formatDateTime(%s, 'dd.MM.yyyy')), '</p>'), '')"
    % (cfg("lastImport"), cfg("lastImport"), cfg("importReminder"), cfg("lastImport"), cfg("lastImport")))))
dig.append(("Compose_Summary", compose(
    "@concat(outputs('Compose_Import_Reminder'), %s, if(empty(concat(%s)), '', concat('<h3>Offene Aufgaben in der Liste</h3><ul>', %s, "
    "'</ul><p><a href=\"%s\">Zur Liste Cases</a></p>')))" % (", ".join(sec_parts), ", ".join(cnt), ", ".join(cnt),
                                                           SITE + "/Lists/Cases"))))
DTO = "if(%s, %s, %s)" % (cfg("test"), cfg("testTo"), cfg("people"))
DSUBJ = "concat(if(%s, '[TEST] ', ''), %s)" % (cfg("test"), fill("DIGEST", "s", [], "Vorsorge: Tagesübersicht"))
DBODY = fill("DIGEST", "b", [("Summary", "outputs('Compose_Summary')"), ("Link", cfg("listUrl"))],
             "<p>Hallo,</p><p>hier die Übersicht von heute:</p>{Summary}")
DBODY = "if(contains(coalesce(%s?['DIGEST']?['b'], '{Summary}'), '{Summary}'), %s, concat(%s, outputs('Compose_Summary')))" % (
    TPL, DBODY, DBODY)
dig.append(("Condition_Digest_senden", cond("@not(empty(outputs('Compose_Summary')))", seq([
    ("Condition_Digest_Shared", cond("@%s" % cfg("shared"),
                                     {"Send_Digest_Shared": send_shared("@{%s}" % DTO, "@{%s}" % DSUBJ, "@{%s}" % DBODY, "Normal")},
                                     {"Send_Digest_Own": send_own("@{%s}" % DTO, "@{%s}" % DSUBJ, "@{%s}" % DBODY, "Normal")}))]))))
dig.append(("Set_LastSchedulerRunAt", F.http("POST", L("Settings") + "/items(@{%s?['Id']})" % SE,
                                             body="{\"LastSchedulerRunAt\": \"@{utcNow()}\"}", merge=True), ALL))
S_DIGEST = seq(dig)

# ---------------------------------------------------------------- zusammensetzen
SCOPES = [("Scope_Import", S_IMPORT), ("Scope_Bescheinigungen", S_CERT), ("Scope_Abschliessen", S_CLOSE),
          ("Scope_Fristen", S_FRIST), ("Scope_Senden", S_SEND), ("Scope_Tagesmail", S_DIGEST)]
prev = KOPF_ENDE
for n, acts in SCOPES:
    sc = scope(acts)
    sc["runAfter"] = {KOPF_ENDE: S} if prev == KOPF_ENDE else {prev: ALL, KOPF_ENDE: S}
    A[n] = sc
    prev = n
RUNLINK = ("concat('https://make.powerautomate.com/environments/', workflow()?['tags']?['environmentName'], '/flows/', "
           "workflow()?['name'], '/runs/', workflow()?['run']?['name'])")
CHK = [("Scope_Kopf", None)] + SCOPES
fail_expr = "@or(%s, contains(string(variables('varDigest')), '\"s\":\"Fehler\"'))" % ", ".join(
    "contains(createArray('Failed', 'TimedOut'), string(actions('%s')?['status'])), "
    "contains(string(result('%s')), '\"status\":\"Failed\"')" % (n, n) for n, _ in CHK)
A["Condition_Fehler"] = cond(fail_expr, {
    "Send_Fehlermail": send_own("@{variables('varAdmin')}", "Vorsorge – Täglich: Fehler im Lauf",
                                "<p>Im täglichen Vorsorge-Flow ist mindestens ein Teil fehlgeschlagen:</p><p>@{concat(%s)}</p>"
                                "<p><a href=\"@{%s}\">Zum Lauf</a></p>"
                                % (", ".join("'%s: ', string(actions('%s')?['status']), '<br>'" % (n, n) for n, _ in CHK),
                                   RUNLINK), "High")})
A["Condition_Fehler"]["runAfter"] = {prev: ALL}

P["definition"]["actions"] = A
P["definition"]["triggers"] = {"Recurrence": {
    "type": "Recurrence",
    "recurrence": {"frequency": "Week", "interval": 1, "timeZone": TZ,
                   "schedule": {"weekDays": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
                                "hours": ["6"], "minutes": [15]}},
    "runtimeConfiguration": {"concurrency": {"runs": 1}}}}
P["displayName"] = "Vorsorge – Täglich"
P.pop("state", None)
os.makedirs(OUT, exist_ok=True)
json.dump(dT, open(os.path.join(OUT, "taeglich_definition.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
pack(tmpT, fpT, dT, "Vorsorge – Täglich", os.path.join(OUT, "Vorsorge_Taeglich_v1.zip"))

# ================================================================= ANTWORT
tmpA, fpA, dA = load(VA)
PA = dA["properties"]
G = Flow(PA["definition"]["actions"])
Q = "triggerOutputs()?['queries']"
TOK = "outputs('Compose_Token')"
CASE = "outputs('Compose_Case')"
ANS = "toLower(coalesce(%s?['a'], ''))" % Q
STYLE = ("<html><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
         "<title>Vorsorge</title></head><body style=\"font-family:Segoe UI,Arial,sans-serif;max-width:560px;margin:40px auto;"
         "padding:0 16px;color:#1b1b1b\"><h2 style=\"color:#171496\">Arbeitsmedizinische Vorsorge</h2>")
END = "</body></html>"


def resp(code, html):
    return {"type": "Response", "kind": "Http", "runAfter": {},
            "inputs": {"statusCode": code, "headers": {"Content-Type": "text/html; charset=utf-8"}, "body": STYLE + html + END}}


AE = "toLower(%s)" % ANS
CONFIRM_URL = "concat(coalesce(outputs('Compose_Settings')?['AnswerFlowUrl'], ''), '&t=', %s, '&a=', %s, '&s=1')" % (TOK, ANS)
yes_no_text = "if(equals(%s, 'ja'), 'Ja, ich möchte die Vorsorge wahrnehmen.', 'Nein, ich möchte die Vorsorge nicht wahrnehmen.')" % ANS
record_ja = {"Status": "Zugesagt", "OfferAnswer": "Ja", "OfferAnsweredAt": "=utcNow()", "AnswerToken": ""}
record_nein = {"Status": "Abgelehnt", "OfferAnswer": "Nein", "OfferAnsweredAt": "=utcNow()", "AnswerToken": "",
               "PeopleAction": "Personio aktualisieren"}


def g_merge(fields):
    parts = []
    for k, v in fields.items():
        if v.startswith("="):
            parts.append('"%s": @{%s}' % (k, esc(v[1:])))
        else:
            parts.append('"%s": "%s"' % (k, v))
    return G.http("POST", L("Cases") + "/items(@{%s?['Id']})" % CASE, body="{" + ", ".join(parts) + "}", merge=True)


confirmed = seq([
    ("Condition_Ja", cond("@equals(%s, 'ja')" % ANS, {"Set_Zugesagt": g_merge(record_ja)},
                          {"Set_Abgelehnt": g_merge(record_nein)})),
    ("Response_Danke", resp(200, "<p><b>Vielen Dank, Ihre Antwort ist gespeichert.</b></p><p>@{if(equals(%s, 'ja'), "
                                 "'Sie bekommen am nächsten Werktag eine Mail mit den Kontaktdaten des Betriebsarztes.', "
                                 "'Wir haben vermerkt, dass Sie die Vorsorge nicht wahrnehmen möchten.')}</p><p>Sie können dieses Fenster schließen.</p>" % ANS)),
])
ask = {"Response_Bestaetigen": resp(200, "<p>Guten Tag @{%s?['FirstName']} @{%s?['LastName']},</p><p>bitte bestätigen Sie Ihre "
                                         "Antwort zur Vorsorge <b>@{%s?['CaseNumber']}</b>:</p><p><b>@{%s}</b></p>"
                                         "<button type=\"button\" onclick=\"this.disabled=true;window.location.href='@{%s}'\" "
                                         "style=\"padding:12px 22px;font-size:16px;background:#171496;color:#fff;border:0;"
                                         "border-radius:6px;cursor:pointer\">Antwort bestätigen</button>"
                                         "<noscript><p>Bitte JavaScript erlauben, um die Antwort zu bestätigen.</p></noscript>" % (CASE, CASE, CASE, yes_no_text, CONFIRM_URL))}
IS_CONFIRM = "@equals(coalesce(%s?['s'], ''), '1')" % Q
valid = seq([("Condition_Bestaetigt", cond(IS_CONFIRM, confirmed, ask))])
invalid_html = ("<p>@{if(not(equals(outputs('Compose_Settings')?['Enabled'], true)), 'Die Antwort ist gerade nicht möglich. Bitte versuchen Sie es später erneut.', if(empty(%s), 'Dieser Link ist nicht mehr gültig. Haben Sie schon geantwortet, ist alles erledigt. Sonst verwenden Sie bitte "
                "die Knöpfe in der neuesten Mail zur Vorsorge.', if(not(equals(%s?['Status'], 'Angebot gesendet')), 'Ihre Antwort liegt uns bereits vor. Vielen Dank.', "
                "'Der Link ist unvollständig. Bitte verwenden Sie die Knöpfe in der Mail.')))}</p>" % (CASE, CASE))
main = seq([
    ("Get_Settings", G.http("GET", L("Settings") + "/items?$filter=Title eq 'Main'&$top=1&$select=Id,Enabled,AnswerFlowUrl")),
    ("Compose_Settings", compose("@first(body('Get_Settings')?['value'])")),
    ("Compose_Token", compose("@{if(equals(length(coalesce(%s?['t'], '')), 36), replace(%s?['t'], '''', ''), "
                              "'00000000-0000-0000-0000-000000000000')}" % (Q, Q))),
    ("Get_Case", G.http("GET", L("Cases") + "/items?$select=Id,Status,CaseNumber,FirstName,LastName,AnswerToken"
                                            "&$filter=AnswerToken eq '@{%s}'&$top=1" % TOK)),
    ("Compose_Case", compose("@first(body('Get_Case')?['value'])")),
    ("Condition_Gueltig", cond("@and(equals(outputs('Compose_Settings')?['Enabled'], true), not(empty(%s)), "
                               "equals(%s?['Status'], 'Angebot gesendet'), equals(%s?['AnswerToken'], %s), "
                               "contains(createArray('ja', 'nein'), %s))" % (CASE, CASE, CASE, TOK, ANS),
                               valid, {"Response_Ungueltig": resp(200, invalid_html)})),
])
PA["definition"]["actions"] = {
    "Scope_Antwort": scope(main),
    "Response_Fehler": resp(500, "<p>Es ist ein technischer Fehler aufgetreten. Bitte versuchen Sie es später erneut oder "
                                 "melden Sie sich beim People-Team.</p>"),
}
PA["definition"]["actions"]["Response_Fehler"]["runAfter"] = {"Scope_Antwort": FAIL}
trig = PA["definition"]["triggers"]["manual"]
trig["inputs"] = {"triggerAuthenticationType": "All", "method": "GET"}
# Keine Parallelitätsgrenze: beim Request-Trigger mit synchroner Response nicht erlaubt
# (InvalidConcurrencyConfiguration, belegt beim Import am 18.12.2026)
trig.pop("runtimeConfiguration", None)
PA["displayName"] = "Vorsorge – Antwort"
PA.pop("state", None)
json.dump(dA, open(os.path.join(OUT, "antwort_definition.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
pack(tmpA, fpA, dA, "Vorsorge – Antwort", os.path.join(OUT, "Vorsorge_Antwort_v1.zip"))
print("ok")
