import {sampleURS, draft, appendEvent, verifyEvents, sampleEvents, inspectLogs, evalFixture, evaluate, modelRecord, hash} from './core.mjs';

const workspace = document.querySelector('#workspace');
const nav = document.querySelector('#nav');
const projects = {
  csv: ['CSV drafting assistant', 'Draft a risk assessment and test scripts from a structured URS. Review the traceability matrix before approving the draft.'],
  evidence: ['Test evidence framework', 'Run the Playwright suite locally to generate fresh evidence. Inspect or download the captured sample here.'],
  audit: ['Audit trail reviewer', 'Screen time-stamped events for review signals. Select a finding to inspect its source event IDs.'],
  pki: ['Trusted signing demo', 'Generate a session-only ECDSA key pair, sign an artifact digest and verify the signature against the current artifact.'],
  eval: ['Agent evaluation harness', 'Score recorded agent outputs for expected claims, exact tool arguments and regression against a known baseline.'],
  model: ['Model validation kit', 'Build a record of intended use, acceptance criteria, monitoring and version change control.']
};

const element = (tag, content, parent = workspace) => {
  const node = document.createElement(tag);
  if (content !== undefined) node.textContent = content;
  parent.append(node);
  return node;
};
const field = (label, value, kind = 'textarea') => {
  const wrapper = element('label', label);
  const control = element(kind, undefined, wrapper);
  control.value = value;
  return control;
};
const button = (where, label, handler, secondary = false) => {
  const control = element('button', label, where);
  if (secondary) control.className = 'secondary';
  control.onclick = async () => {
    control.disabled = true;
    try { await handler(); } catch (error) {
      const status = where.parentElement.querySelector('.status');
      if (status) {status.classList.add('error'); status.textContent = error.message;}
      else console.error(error);
    } finally { control.disabled = false; }
  };
  return control;
};
const make = (name, className) => {
  const node = element(name);
  node.className = className;
  return node;
};
const stringify = value => JSON.stringify(value, null, 2);
const download = (value, filename) => {
  const url = URL.createObjectURL(new Blob([stringify(value)], {type:'application/json'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
const table = (parent, columns, rows) => {
  const grid = element('table', undefined, parent);
  const head = element('tr', undefined, element('thead', undefined, grid));
  for (const column of columns) element('th', column, head).scope = 'col';
  const body = element('tbody', undefined, grid);
  for (const row of rows) {
    const line = element('tr', undefined, body);
    for (const value of row) element('td', String(value), line);
  }
};

function csv() {
  const input = field('Requirements specification', sampleURS);
  const actions = make('div','actions');
  const status = make('p','status');
  const result = make('div','result');
  let session = JSON.parse(localStorage.getItem('assurance-csv-v1') || '{"rows":[],"events":[]}');
  if (session.urs) input.value = session.urs;
  const reviewer = 'Demo reviewer';
  const imported = field('Import model-assisted draft (JSON file)', '', 'input');
  imported.type = 'file';
  imported.accept = 'application/json,.json';
  const show = () => {
    localStorage.setItem('assurance-csv-v1', stringify(session));
    result.replaceChildren();
    if (!session.rows.length) return;
    status.classList.remove('error');
    status.textContent = session.decision || 'Draft awaiting human review';
    table(result, ['Requirement','Provisional risk','Traceable tests'],
      session.rows.map(r => [r.id + ' · ' + r.title, r.risk, r.scripts.map(s => s.testId).join(', ')]));
    for (const row of session.rows) {
      const details = element('details', undefined, result);
      element('summary', row.id + ' scripts and risk rationale', details);
      element('pre', stringify({rationale:row.rationale,scripts:row.scripts}), details);
    }
    const details = element('details', undefined, result);
    element('summary', 'Activity history · ' + session.events.length + ' event(s)', details);
    element('pre', stringify(session.events), details);
  };
  button(actions, 'Generate draft', async () => {
    const rows = draft(input.value);
    const digest = await hash(stringify(rows));
    session = {urs:input.value, rows, digest, events:await appendEvent(session.events, 'draft_created', 'Rules adapter', {digest, requirements:rows.length})};
    show();
  });
  button(actions, 'Load model draft', async () => {
    const file = imported.files[0];
    if (!file || file.size > 2000000) throw new Error('Select a draft JSON file under 2 MB.');
    const incoming = JSON.parse(await file.text());
    const expected = draft(incoming.urs);
    if (!Array.isArray(incoming.rows) || incoming.rows.length !== expected.length ||
        incoming.rows.some((row, i) => row.id !== expected[i].id || row.title !== expected[i].title ||
          row.acceptance !== expected[i].acceptance || !Array.isArray(row.scripts) ||
          row.scripts.length !== expected[i].scripts.length ||
          row.scripts.some((script, j) => script.testId !== expected[i].scripts[j].testId)) ||
        incoming.digest !== await hash(stringify(incoming.rows)) ||
        !Array.isArray(incoming.events) || !await verifyEvents(incoming.events) ||
        incoming.events.at(-1)?.action !== 'review_requested' ||
        incoming.events.at(-1)?.details?.digest !== incoming.digest) {
      throw new Error('The imported draft failed traceability or integrity checks.');
    }
    const events = await appendEvent(session.events, 'model_draft_imported', reviewer,
      {digest:incoming.digest, modelAudit:incoming.events});
    session = {urs:incoming.urs, rows:incoming.rows, digest:incoming.digest, events};
    input.value = session.urs;
    show();
  }, true);
  const review = async decision => {
    if (!session.rows.length || session.urs !== input.value) throw new Error('Generate a draft for the current requirements first.');
    if (session.decision) throw new Error('This draft already has a decision. Generate a new revision to review again.');
    const reason = workspace.querySelector('#review-note').value.trim();
    if (!reason) throw new Error('Enter a review note before recording a decision.');
    session.events = await appendEvent(session.events, decision, reviewer, {digest:session.digest, reason});
    session.decision = decision;
    show();
  };
  button(actions, 'Approve draft', () => review('Approved by demo reviewer'), true);
  button(actions, 'Request revision', () => review('Revision requested'), true);
  button(actions, 'Verify audit history', async () => {
    status.classList.remove('error');
    status.textContent = await verifyEvents(session.events) ? 'Audit chain verified' : 'Audit chain failed verification';
  }, true);
  button(actions, 'Download draft', () => {
    if (!session.rows.length) throw new Error('Generate a draft first.');
    download(session, 'validation-draft.json');
  }, true);
  field('Review note', '', 'input').id = 'review-note';
  show();
}

async function evidence() {
  const status = make('p','status');
  const result = make('div','result');
  const response = await fetch('evidence/manifest.json');
  if (!response.ok) {status.textContent = 'Run python tools/evidence.py to generate the browser evidence.'; return;}
  const manifest = await response.json();
  status.textContent = manifest.runs.filter(run => run.passed).length + ' of ' + manifest.runs.length + ' checks passed';
  table(result, ['Qualification','Observed result','Captured UTC'], manifest.runs.map(r => [r.stage, r.observed, r.at]));
  const links = element('p', undefined, result);
  const report = element('a','Download executed report (PDF)',links);
  report.href = 'evidence/executed-report.pdf';
  for (const [label,filename] of [['Run manifest','manifest.json'],['Browser log','browser-log.json']]) {
    links.append(' · ');
    element('a',label,links).href = 'evidence/' + filename;
  }
  for (const run of manifest.runs) {
    const details = element('details', undefined, result);
    element('summary', run.stage + ' screenshot', details);
    const item = element('a', 'View captured evidence', details);
    item.href = 'evidence/' + run.screenshot;
  }
}

function audit() {
  const input = field('Audit events (JSON)', stringify(sampleEvents));
  const actions = make('div','actions');
  const status = make('p','status');
  const result = make('div','result');
  let findings = [];
  button(actions, 'Review events', () => {
    const events = JSON.parse(input.value);
    findings = inspectLogs(events);
    status.classList.remove('error');
    status.textContent = findings.length + ' findings across ' + events.length + ' events';
    result.replaceChildren();
    for (const finding of findings) {
      const entry = element('details', undefined, result);
      element('summary', finding.rule + ' · ' + finding.actor, entry);
      element('p', finding.control, entry);
      element('pre', stringify(events.filter(e => finding.evidence.includes(e.id))), entry);
    }
  });
  button(actions, 'Download findings', () => download(findings, 'audit-findings.json'), true);
}

function pki() {
  const input = field('Artifact contents', 'Assurance Lab release manifest · build 104');
  const actions = make('div','actions');
  const status = make('p','status');
  const result = make('div','result');
  const signing = {name:'ECDSA',hash:'SHA-256'};
  const keyType = {name:'ECDSA',namedCurve:'P-256'};
  let publicKey, signature, digest;
  const encode = value => new TextEncoder().encode(value);
  button(actions, 'Sign artifact', async () => {
    const pair = await crypto.subtle.generateKey(keyType,false,['sign','verify']);
    digest = await hash(input.value);
    signature = await crypto.subtle.sign(signing,pair.privateKey,encode(digest));
    publicKey = pair.publicKey;
    status.classList.remove('error');
    status.textContent = 'Artifact signed with a session-only key';
    result.replaceChildren();
    element('pre', 'SHA-256\n' + digest, result);
  });
  button(actions, 'Verify artifact', async () => {
    if (!signature) throw new Error('Sign an artifact first.');
    const valid = await crypto.subtle.verify(signing,publicKey,signature,encode(await hash(input.value)));
    status.classList.toggle('error', !valid);
    status.textContent = valid ? 'Signature valid' : 'Signature invalid for the current contents';
  }, true);
}

function evaluations() {
  const input = field('Evaluation cases (JSON)', stringify(evalFixture));
  const actions = make('div','actions');
  const status = make('p','status');
  const result = make('div','result');
  let report;
  button(actions, 'Run evaluation', () => {
    report = evaluate(JSON.parse(input.value));
    status.classList.remove('error');
    status.textContent = report.filter(r => r.passed).length + '/' + report.length + ' passed · ' + report.filter(r => r.regression).length + ' regression(s)';
    result.replaceChildren();
    table(result, ['Case','Result','Tool call','Unsupported claims','Missing claims'], report.map(r => [r.id, r.passed?'Pass':'Fail', r.toolCorrect?'Correct':'Incorrect',r.unsupported.join(', '),r.missing.join(', ')]));
  });
  button(actions, 'Download report', () => {
    if (!report) throw new Error('Run evaluation first.');
    download(report, 'agent-evaluation.json');
  }, true);
}

function models() {
  const defaults = {name:'Document classifier',version:'1.1',previousVersion:'1.0',
    intendedUse:'Suggest a document category for reviewer confirmation.',threshold:.9,baseline:.95,current:.88,reason:'Synthetic vocabulary refresh'};
  const input = field('Validation inputs (JSON)', stringify(defaults));
  const actions = make('div','actions');
  const status = make('p','status');
  const result = make('div','result');
  element('a','Download the blank validation template').href = 'templates/model-validation.md';
  let record;
  button(actions, 'Generate validation pack', () => {
    record = modelRecord(JSON.parse(input.value));
    status.classList.remove('error');
    status.textContent = [record.acceptance.passes ? 'Acceptance threshold met' : 'Acceptance threshold missed',
      record.monitoring.alert ? 'Drift alert' : 'Drift threshold clear'].join(' · ');
    result.replaceChildren();
    element('pre',stringify(record),result);
  });
  button(actions, 'Download validation pack', () => {
    if (!record) throw new Error('Generate the pack first.');
    download(record, 'model-validation.json');
  }, true);
}

const views = {csv,evidence,audit,pki,eval:evaluations,model:models};
function render() {
  const key = location.hash.slice(1);
  const selected = Object.hasOwn(projects,key) ? key : 'csv';
  nav.replaceChildren();
  workspace.replaceChildren();
  for (const [id,[title]] of Object.entries(projects)) {
    const link = element('a',title,nav);
    link.href = '#' + id;
    if (id === selected) link.setAttribute('aria-current','page');
  }
  element('h2',projects[selected][0]);
  element('p',projects[selected][1]);
  Promise.resolve(views[selected]()).catch(error => console.error(error));
}
window.addEventListener('hashchange',render);
render();
