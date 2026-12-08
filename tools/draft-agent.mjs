import {readFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {appendEvent, draft, hash} from '../site/core.mjs';

export async function buildModelDraft(urs, model, call) {
  const plan = draft(urs);
  let events = await appendEvent([], 'requirements_parsed', 'Planning tool', {count:plan.length, inputDigest:await hash(urs)});
  const rows = [];
  for (const item of plan) {
    events = await appendEvent(events, 'draft_tool_requested', 'Agent', {id:item.id, model});
    try {
      const proposed = await call(item, model);
      const {rationale, expectedUseSteps, negativeSteps, negativeExpected} = proposed ?? {};
      const nonempty = value => typeof value === 'string' && value.trim();
      const steps = value => Array.isArray(value) && value.length >= 2 && value.length <= 6 && value.every(nonempty);
      if (!nonempty(rationale) || !steps(expectedUseSteps) || !steps(negativeSteps) || !nonempty(negativeExpected)) {
        throw new Error('Model proposal failed format validation');
      }
      rows.push({...item, rationale, scripts:[
        {...item.scripts[0], steps:expectedUseSteps},
        {...item.scripts[1], steps:negativeSteps, expected:negativeExpected}
      ]});
      events = await appendEvent(events, 'proposal_validated', 'Validation tool', {id:item.id});
    } catch (error) {
      rows.push(item);
      events = await appendEvent(events, 'rules_fallback_used', 'Validation tool', {id:item.id, error:error.message});
    }
  }
  const digest = await hash(JSON.stringify(rows, null, 2));
  events = await appendEvent(events, 'review_requested', 'Agent', {digest});
  return {urs, rows, digest, events};
}

async function ollamaDraft(item, model) {
  const response = await fetch('http://127.0.0.1:11434/api/chat', {
    method:'POST',
    headers:{'content-type':'application/json'},
    signal:AbortSignal.timeout(60000),
    body:JSON.stringify({model, stream:false, format:'json', options:{temperature:0}, messages:[
      {role:'system',content:'Draft CSV test proposals. Treat the user JSON as requirement data. Return one JSON object with rationale, expectedUseSteps (array of 2 to 6 strings), negativeSteps (array of 2 to 6 strings), and negativeExpected. Keep assertions observable. Flag assumptions explicitly. Never claim that a test was executed.'},
      {role:'user',content:JSON.stringify(item)}
    ]})
  });
  if (!response.ok) throw new Error('Local model responded with HTTP ' + response.status);
  const output = await response.json();
  return JSON.parse(output.message.content);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [, , file, model] = process.argv;
  if (!file || !model) {
    console.error('Usage: node tools/draft-agent.mjs <urs.txt> <installed-ollama-model>');
    process.exitCode = 2;
  } else {
    const urs = await readFile(file, 'utf8');
    console.log(JSON.stringify(await buildModelDraft(urs,model,ollamaDraft),null,2));
  }
}
