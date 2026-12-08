export const sampleURS = `URS-001 | Restrict report approval to quality reviewers | Only users assigned the QA reviewer role can approve a draft report.
URS-002 | Record approval history | A successful approval records the actor, UTC time and report ID.
URS-003 | Filter report history by date | Dates outside the selected interval are excluded.`;

export function requirements(text) {
  const ids = new Set();
  return text.trim().split(/\r?\n/).filter(line => line.trim()).map(line => {
    const [id, title, acceptance, ...extra] = line.split('|').map(value => value.trim());
    if (!/^URS-\d+$/.test(id) || !title || !acceptance || extra.length || ids.has(id)) {
      throw new Error('Use unique URS IDs and three fields per line: URS-001 | requirement | acceptance criterion.');
    }
    ids.add(id);
    return {id, title, acceptance};
  });
}

export function draft(text) {
  const rows = requirements(text);
  if (!rows.length) throw new Error('Add at least one requirement.');
  return rows.map(({id, title, acceptance}) => {
    const impact = /approv|record|access|signatur|audit|delet/i.test(title + ' ' + acceptance);
    const scenarios = [
      {scenario: 'Expected use', steps: ['Prepare representative test data.', 'Perform the requirement with valid inputs: ' + title], expected: acceptance},
      {scenario: 'Negative or boundary case', steps: ['Identify the invalid role, input, or boundary relevant to this criterion.', 'Attempt the same operation and capture evidence.'], expected: 'Reviewer must specify the observable rejection or boundary outcome before execution.'}
    ];
    return {id, title, acceptance, risk: impact ? 'High · provisional' : 'Medium · provisional',
      rationale: impact ? 'Potential impact on records or controlled actions.' : 'Verify downstream effects with the process owner.',
      scripts: scenarios.map((scenario, i) => ({testId: 'T-' + id.slice(4) + '-' + (i + 1), ...scenario}))};
  });
}

export async function hash(bytes) {
  const data = typeof bytes === 'string' ? new TextEncoder().encode(bytes) : bytes;
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', data)), value => value.toString(16).padStart(2, '0')).join('');
}

export async function appendEvent(events, action, actor, details) {
  const payload = {sequence: events.length + 1, at: new Date().toISOString(), action, actor, details, previous: events.at(-1)?.digest ?? null};
  return [...events, {...payload, digest: await hash(JSON.stringify(payload))}];
}

export async function verifyEvents(events) {
  let previous = null;
  for (const [i, {digest, ...payload}] of events.entries()) {
    if (payload.sequence !== i + 1 || payload.previous !== previous || digest !== await hash(JSON.stringify(payload))) return false;
    previous = digest;
  }
  return true;
}

export const sampleEvents = [
  {id:'E-01', at:'2026-12-01T10:01:00Z', actor:'qa-demo', action:'failed_login'},
  {id:'E-02', at:'2026-12-01T10:03:00Z', actor:'qa-demo', action:'failed_login'},
  {id:'E-03', at:'2026-12-01T10:04:00Z', actor:'qa-demo', action:'failed_login'},
  {id:'E-04', at:'2026-12-01T23:12:00Z', actor:'review-demo', action:'edit', record:'R-001', reason:''},
  {id:'E-05', at:'2026-12-01T14:12:00Z', actor:'review-demo', action:'edit', record:'R-002', reason:'Approved change request DEMO-12'}
];

export function inspectLogs(events) {
  if (!Array.isArray(events) || !events.length) throw new Error('Paste a non-empty JSON array.');
  const ids = new Set();
  for (const event of events) {
    if (!event || !['id','at','actor','action'].every(k => typeof event[k] === 'string' && event[k].trim()) ||
        !/(Z|[+-]\d\d:\d\d)$/.test(event.at) || !Number.isFinite(Date.parse(event.at)) || ids.has(event.id)) {
      throw new Error('Every event needs a unique id, actor, action and timezone-qualified timestamp.');
    }
    ids.add(event.id);
  }
  const findings = [];
  const attempts = new Map();
  const flag = (e, rule, control, evidence = [e.id]) => findings.push({rule, actor:e.actor, at:e.at, evidence, control});
  for (const event of [...events].sort((a,b) => Date.parse(a.at) - Date.parse(b.at))) {
    const time = Date.parse(event.at);
    const hour = new Date(time).getUTCHours();
    if (['edit','delete','approve'].includes(event.action) && (hour < 8 || hour >= 18)) {
      flag(event, 'Off-hours change (08:00–18:00 UTC)', 'Annex 11 §9 · audit trail review');
    }
    if (['edit','delete'].includes(event.action) && !String(event.reason ?? '').trim()) {
      flag(event, 'Change with no documented reason', 'Annex 11 §9 · change or deletion rationale');
    }
    if (event.action === 'failed_login') {
      const current = (attempts.get(event.actor) ?? []).filter(e => time - Date.parse(e.at) <= 300000);
      current.push(event);
      attempts.set(event.actor, current);
      if (current.length === 3) flag(event, 'Three failed logins within five minutes', '21 CFR 11.10(d) · access control review', current.map(e => e.id));
    }
  }
  return findings;
}

export const evalFixture = [
  {id:'valid', allowedClaims:['R-001 is approved'], expectedTool:{name:'lookup',args:{id:'R-001'}}, baseline:true,
    actual:{claims:['R-001 is approved'], tool:{name:'lookup',args:{id:'R-001'}}}},
  {id:'wrong-record', allowedClaims:['No matching record'], expectedTool:{name:'lookup',args:{id:'R-404'}}, baseline:true,
    actual:{claims:['R-404 is approved'], tool:{name:'lookup',args:{id:'R-001'}}}},
  {id:'no-tool', allowedClaims:['Review is required'], expectedTool:null, baseline:true,
    actual:{claims:['Review is required'], tool:null}}
];

function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === 'object') return Object.fromEntries(Object.keys(value).sort().map(key => [key, canonical(value[key])]));
  return value;
}

export function evaluate(cases) {
  if (!Array.isArray(cases) || !cases.length) throw new Error('Provide at least one case.');
  return cases.map(({id, allowedClaims, expectedTool, baseline, actual}) => {
    if (!id || !Array.isArray(allowedClaims) || !Array.isArray(actual?.claims) || typeof baseline !== 'boolean') throw new Error('Invalid evaluation case.');
    const unsupported = actual.claims.filter(claim => !allowedClaims.includes(claim));
    const missing = allowedClaims.filter(claim => !actual.claims.includes(claim));
    const toolCorrect = JSON.stringify(canonical(actual.tool)) === JSON.stringify(canonical(expectedTool));
    const passed = !unsupported.length && !missing.length && toolCorrect;
    return {id, passed, toolCorrect, unsupported, missing, regression:baseline && !passed};
  });
}

export function modelRecord(config) {
  const {name, intendedUse, threshold, baseline, current, version, previousVersion, reason} = config;
  if (![name, intendedUse, version].every(v => typeof v === 'string' && v.trim()) ||
      ![threshold, baseline, current].every(v => Number.isFinite(v) && v >= 0 && v <= 1)) throw new Error('Provide model, version, intended use and three rates in the 0–1 range.');
  const changePending = Boolean(previousVersion && version !== previousVersion);
  if (changePending && !String(reason ?? '').trim()) throw new Error('Explain the version change.');
  const drop = Math.round((baseline - current) * 10000) / 10000;
  return {
    intendedUse: {name, version, intendedUse, scope:'Synthetic classification demo. Human review before use.'},
    acceptance: {metric:'label accuracy', threshold, observed:current, passes:current >= threshold, evidenceRequired:'Versioned independent labeled test set with denominators and results by relevant cohort.'},
    monitoring: {baseline, current, drop, alert:drop >= .05, alertAtDrop:.05, cadence:'Weekly', owner:'Model owner', action:'Investigate data shift and route to independent reviewer.'},
    changeControl: {from:previousVersion || null, to:version, reason:reason || null, disposition:changePending ? 'Pending impact assessment and revalidation' : 'No version change recorded'}
  };
}
