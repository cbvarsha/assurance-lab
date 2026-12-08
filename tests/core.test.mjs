import {test} from 'node:test';
import assert from 'node:assert/strict';
import {sampleURS, draft, requirements, hash, appendEvent, verifyEvents, sampleEvents, inspectLogs, evalFixture, evaluate, modelRecord} from '../site/core.mjs';

test('each requirement is covered by two distinct draft tests', () => {
  const rows = draft(sampleURS);
  assert.equal(rows.length, 3);
  assert.equal(new Set(rows.flatMap(r => r.scripts.map(t => t.testId))).size, 6);
  assert.equal(rows[0].scripts[0].expected, rows[0].acceptance);
});

test('rejects empty or repeated requirements', () => {
  assert.throws(() => draft('  '));
  assert.throws(() => requirements('URS-1 | Title | Criterion\nURS-1 | Title | Criterion'));
});

test('audit chain rejects changed field values and reordered events', async () => {
  const first = await appendEvent([], 'draft', 'fixture', {digest:await hash('sample')});
  const chain = await appendEvent(first, 'approved', 'qa', {reason:'Reviewed'});
  assert.equal(await verifyEvents(chain), true);
  assert.equal(await verifyEvents([chain[0], {...chain[1], actor:'different'}]), false);
  assert.equal(await verifyEvents([...chain].reverse()), false);
});

test('audit reviewer reports three known findings for unordered input', () => {
  const findings = inspectLogs([...sampleEvents].reverse());
  assert.equal(findings.length, 3);
  assert.deepEqual(findings[0].evidence, ['E-01','E-02','E-03']);
});

test('audit reviewer rejects invalid timestamps and does not flag spaced logins', () => {
  assert.throws(() => inspectLogs([{...sampleEvents[0],at:'2026-12-01T10:00:00'}]));
  assert.equal(inspectLogs(sampleEvents.slice(0, 3).map((e,i) => ({...e,at:'2026-12-01T10:' + [10,20,30][i] + ':00Z'}))).length, 0);
});

test('evaluator detects wrong tool arguments, unsupported and missing claims', () => {
  const [good, wrong, noTool] = evaluate(evalFixture);
  assert.equal(good.passed, true);
  assert.equal(wrong.regression, true);
  assert.equal(wrong.toolCorrect, false);
  assert.equal(wrong.unsupported.length, 1);
  assert.equal(wrong.missing.length, 1);
  assert.equal(noTool.passed, true);
});

test('model requires change justification and includes an inclusive drift boundary', () => {
  const sample = {name:'Model',version:'2',previousVersion:'1',intendedUse:'Suggestion',threshold:.90,baseline:.95,current:.9};
  assert.throws(() => modelRecord(sample));
  const result = modelRecord({...sample, reason:'Vocabulary update'});
  assert.equal(result.monitoring.drop, .05);
  assert.equal(result.monitoring.alert, true);
  assert.equal(result.acceptance.passes, true);
});

test('model adapter validates proposals, preserves IDs, and records fallback', async () => {
  const {buildModelDraft} = await import('../tools/draft-agent.mjs');
  const result = await buildModelDraft(sampleURS, 'demo-test-adapter', async ({id}) => id === 'URS-002' ? {} : ({
    rationale:'Controlled action',
    expectedUseSteps:['Sign in as reviewer', 'Approve a draft'],
    negativeSteps:['Sign in as viewer', 'Attempt to approve'],
    negativeExpected:'Approval denied'
  }));
  assert.equal(result.rows[0].scripts[0].expected, result.rows[0].acceptance);
  assert.deepEqual(result.rows[1],draft(sampleURS)[1]);
  assert.equal(result.events.filter(e => e.action === 'rules_fallback_used').length,1);
  assert.equal(result.events.at(-1).action,'review_requested');
  assert.equal(await verifyEvents(result.events),true);
});
