// Vorsorge-System: Spalten, Liste "Managers", Einstellungen und Vorlagen für Flow-Version 1 (Stand 18.12.2026)
// Ausführen: https://technoformgroup.sharepoint.com/sites/Betriebsarzt1 öffnen -> F12 -> Konsole -> einfügen -> Enter
// Wiederholbar: Vorhandenes wird übersprungen, nichts wird gelöscht. Ergebnis danach: copy(vsOut)
(async () => {
  const site = 'https://technoformgroup.sharepoint.com/sites/Betriebsarzt1';
  const log = [];
  const say = (t) => { log.push(t); console.log(t); };
  const nm = 'application/json;odata=nometadata';
  const vb = 'application/json;odata=verbose';
  const ctx = await (await fetch(site + '/_api/contextinfo', { method: 'POST', headers: { Accept: nm } })).json();
  const dg = ctx.FormDigestValue;
  const get = async (u) => { const r = await fetch(site + u, { headers: { Accept: nm } }); return { ok: r.ok, status: r.status, j: r.ok ? await r.json() : await r.text() }; };
  const post = async (u, body, verbose, extra) => {
    const h = Object.assign({ Accept: nm, 'Content-Type': verbose ? vb : nm, 'X-RequestDigest': dg }, extra || {});
    const r = await fetch(site + u, { method: 'POST', headers: h, body: JSON.stringify(body) });
    const t = await r.text();
    return { ok: r.ok, status: r.status, t };
  };
  const L = (n) => `/_api/web/lists/getbytitle('${n}')`;

  // ---- 1) Liste Managers
  let m = await get(L('Managers') + '?$select=Id');
  if (!m.ok) {
    const r = await post('/_api/web/lists', { __metadata: { type: 'SP.List' }, BaseTemplate: 100, Title: 'Managers',
      Description: 'Führungskraft je Abteilung (Abteilung = Wert der Spalte "Abteilung" im Personio-Export)' }, true);
    say(`Liste Managers anlegen: ${r.ok ? 'ok' : 'FEHLER ' + r.status + ' ' + r.t.slice(0, 200)}`);
    const t = await post(L('Managers') + "/fields/getbyinternalnameortitle('Title')", { __metadata: { type: 'SP.Field' }, Title: 'Abteilung' }, true,
      { 'X-HTTP-Method': 'MERGE', 'IF-MATCH': '*' });
    say(`  Titel-Spalte in "Abteilung" umbenennen: ${t.ok ? 'ok' : 'FEHLER ' + t.status}`);
  } else { say('Liste Managers: schon vorhanden'); }

  // ---- 2) Spalten
  const fields = [
    ['Settings', 'LeadDays', '<Field Type="Number" DisplayName="LeadDays" Name="LeadDays" StaticName="LeadDays"><Default>40</Default></Field>'],
    ['Settings', 'QuarterBufferDays', '<Field Type="Number" DisplayName="QuarterBufferDays" Name="QuarterBufferDays" StaticName="QuarterBufferDays"><Default>40</Default></Field>'],
    ['Settings', 'AllowedMailDomain', '<Field Type="Text" DisplayName="AllowedMailDomain" Name="AllowedMailDomain" StaticName="AllowedMailDomain"><Default>technoform.com</Default></Field>'],
    ['Settings', 'AnswerFlowUrl', '<Field Type="Note" DisplayName="AnswerFlowUrl" Name="AnswerFlowUrl" StaticName="AnswerFlowUrl" NumLines="3" RichText="FALSE" UnlimitedLengthInDocumentLibrary="FALSE" />'],
    ['Settings', 'SendFromPeopleMailbox', '<Field Type="Boolean" DisplayName="SendFromPeopleMailbox" Name="SendFromPeopleMailbox" StaticName="SendFromPeopleMailbox"><Default>0</Default></Field>'],
    ['Cases', 'AnswerToken', '<Field Type="Text" DisplayName="AnswerToken" Name="AnswerToken" StaticName="AnswerToken" />'],
    ['Cases', 'ArchivedInPersonio', '<Field Type="Boolean" DisplayName="In Personio erledigt" Name="ArchivedInPersonio" StaticName="ArchivedInPersonio"><Default>0</Default></Field>'],
    ['Managers', 'ManagerName', '<Field Type="Text" DisplayName="ManagerName" Name="ManagerName" StaticName="ManagerName" />'],
    ['Managers', 'ManagerMail', '<Field Type="Text" DisplayName="ManagerMail" Name="ManagerMail" StaticName="ManagerMail" />'],
  ];
  for (const [list, name, xml] of fields) {
    const ex = await get(L(list) + `/fields/getbyinternalnameortitle('${name}')?$select=InternalName`);
    if (ex.ok) { say(`${list}.${name}: schon vorhanden`); continue; }
    const r = await post(L(list) + '/fields/createfieldasxml',
      { parameters: { __metadata: { type: 'SP.XmlSchemaFieldCreationInformation' }, SchemaXml: xml, Options: 24 } }, true);
    const chk = await get(L(list) + `/fields/getbyinternalnameortitle('${name}')?$select=InternalName`);
    say(`${list}.${name}: ${r.ok && chk.ok && chk.j.InternalName === name ? 'angelegt' : 'FEHLER ' + r.status + ' ' + (chk.ok ? 'interner Name ' + chk.j.InternalName : r.t.slice(0, 200))}`);
  }

  // ---- 2b) Indizes auf Cases (Filter im Flow bleiben auch über 5000 Einträge schnell und erlaubt)
  for (const name of ['AnswerToken', 'ArchivedInPersonio', 'PeopleAction', 'Status']) {
    const r = await post(L('Cases') + `/fields/getbyinternalnameortitle('${name}')`, { __metadata: { type: 'SP.Field' }, Indexed: true }, true,
      { 'X-HTTP-Method': 'MERGE', 'IF-MATCH': '*' });
    say(`Index Cases.${name}: ${r.ok ? 'ok' : 'FEHLER ' + r.status}`);
  }
  const ver = await get(L('Cases') + '?$select=EnableVersioning');
  say(`Cases Versionierung: ${ver.ok ? (ver.j.EnableVersioning ? 'AN (bitte ausschalten, sonst bleiben Namen im Versionsverlauf)' : 'aus') : 'unbekannt'}`);

  // ---- 3) Einträge (gleicher Schreibweg wie im Flow: POST mit odata=nometadata)
  const addIfMissing = async (list, filter, item, label) => {
    const ex = await get(L(list) + `/items?$select=Id&$filter=${encodeURIComponent(filter)}`);
    if (ex.ok && ex.j.value.length > 0) { say(`${label}: schon vorhanden`); return; }
    const r = await post(L(list) + '/items', item, false);
    say(`${label}: ${r.ok ? 'angelegt' : 'FEHLER ' + r.status + ' ' + r.t.slice(0, 300)}`);
  };
  for (const dep of ['Extrusion Produktion', 'Extrusion Büro', 'TP1', 'TP2', 'MS']) {
    await addIfMissing('Managers', `Title eq '${dep}'`, { Title: dep }, `Managers: ${dep}`);
  }
  await addIfMissing('ExamTypes', "GCode eq 'JArbSchG'", { Title: 'JArbSchG 33', GCode: 'JArbSchG',
    ExamName: 'Nachuntersuchung Jugendarbeitsschutz (§ 33 JArbSchG)', LeadDays: 40, OfferIntervalMonths: 12, Active: false },
    'ExamTypes: JArbSchG 33 (ausgeschaltet, bis People entscheidet)');
  await addIfMissing('ExamRules', "ExamCode eq 'JArbSchG 33'", { Title: 'JArbSchG 33 / *', ExamCode: 'JArbSchG 33', Area: '*',
    ObligationType: 'Pflicht' }, 'ExamRules: JArbSchG 33 / * = Pflicht');
  await addIfMissing('MailTemplates', "Title eq 'INTENSIVE_OFFER'", {
    Title: 'INTENSIVE_OFFER', Recipient: 'Mitarbeitende', Purpose: 'Angebot, T-10, noch keine Antwort. Ersetzt die erste Angebotsmail, alte Knöpfe gelten nicht mehr.',
    Subject: 'Dringend: Ihre Rückmeldung zur arbeitsmedizinischen Vorsorge',
    BodyHtml: '<p>Guten Tag {FirstName} {LastName},</p><p><b>Diese Nachricht ersetzt unsere Mail vom {FirstMailDate}.</b> Wir haben noch keine Rückmeldung von Ihnen. Die Vorsorge ist bis <b>{DueDate}</b> fällig:</p>{ExamList}<p>Bitte antworten Sie jetzt. Die Knöpfe in der früheren Mail gelten nicht mehr.</p>{Buttons}<p>Viele Grüße<br>Ihr People-Team</p>'
  }, 'MailTemplates: INTENSIVE_OFFER');

  // ---- 4) Settings "Main"
  const s = await get(L('Settings') + "/items?$filter=Title eq 'Main'&$top=1");
  if (!s.ok || s.j.value.length === 0) { say('FEHLER: Settings-Eintrag "Main" fehlt'); }
  else {
    const it = s.j.value[0];
    const upd = { LeadDays: 40, QuarterBufferDays: 40, AllowedMailDomain: 'technoform.com', SendFromPeopleMailbox: false,
      PeopleMail: 'personaler.oesde@technoform.com', ImportReminderDays: 95, TestMode: true };
    if (!it.TestRecipient) { upd.TestRecipient = 'josias.assefaw@technoform.com'; }
    if (!it.AdminMail) { upd.AdminMail = 'josias.assefaw@technoform.com'; }
    const r = await post(L('Settings') + `/items(${it.Id})`, upd, false, { 'X-HTTP-Method': 'MERGE', 'IF-MATCH': '*' });
    say(`Settings Main aktualisieren: ${r.ok ? 'ok' : 'FEHLER ' + r.status + ' ' + r.t.slice(0, 300)}`);
    const n = (await get(L('Settings') + `/items(${it.Id})`)).j;
    say('Settings jetzt: ' + ['Enabled', 'TestMode', 'TestRecipient', 'AdminMail', 'PeopleMail', 'DoctorMail', 'SimDate', 'LeadDays',
      'IntensiveDays', 'QuarterBufferDays', 'MinDaysAfterInvite', 'MaxNewPerDay', 'ImportReminderDays', 'DeleteImportFile',
      'AllowedMailDomain', 'SendFromPeopleMailbox'].map(k => `${k}=${n[k]}`).join(' | ') + ` | AnswerFlowUrl=${n.AnswerFlowUrl ? 'gesetzt' : 'leer'}`);
  }

  // ---- 5) Kontrolle für Claude: Untersuchungen, Regeln, Vorlagen
  const et = await get(L('ExamTypes') + '/items?$select=Title,GCode,Active,OfferIntervalMonths&$top=100');
  say('ExamTypes: ' + et.j.value.map(x => `${x.Title}/${x.GCode}/${x.Active ? 'an' : 'aus'}/${x.OfferIntervalMonths}`).join(', '));
  const er = await get(L('ExamRules') + '/items?$select=ExamCode,Area,ObligationType&$top=500');
  say('ExamRules: ' + er.j.value.map(x => `${x.ExamCode}|${x.Area}|${x.ObligationType}`).join(', '));
  const mt = await get(L('MailTemplates') + '/items?$select=Title,Subject,BodyHtml&$top=100');
  say('MailTemplates: ' + mt.j.value.map(x => `${x.Title}[${((x.Subject || '') + (x.BodyHtml || '')).match(/\{[A-Za-z]+\}/g) || []}]`).join(' ; '));
  window.vsOut = log.join('\n');
  console.log('FERTIG. Jetzt eingeben: copy(vsOut)');
})();
