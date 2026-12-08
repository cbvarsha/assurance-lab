const $ = id => document.getElementById(id);
let session, selected, auditPage;
const say = message => { $('status').textContent = message; };
const put = (parent, tag, value) => {
  const node = document.createElement(tag);
  node.textContent = value;
  parent.append(node);
  return node;
};
const option = (parent, key, label) => {const node=put(parent,'option',label);node.value=key;};
const request = async (path, method='GET', body) => {
  const headers = session ? {Authorization:'Bearer ' + session.token} : {};
  if(body) headers['Content-Type']='application/json';
  const response = await fetch(path,{method,headers,body:body && JSON.stringify(body)});
  if(!response.ok){
    if(response.status===401 && session) reset();
    const data=await response.json().catch(()=>({}));
    throw new Error(typeof data.detail==='string' ? data.detail : 'Request rejected. Check your inputs.');
  }
  if(response.status===204) return;
  return path.endsWith('.pdf') ? response.blob() : response.json();
};
const handle = (id, event, task) => {
  $(id).addEventListener(event,async e=>{
    e.preventDefault();
    const button=e.submitter ?? (e.currentTarget.tagName==='BUTTON' ? e.currentTarget : null);
    if(button) button.disabled=true;
    try{await task(e);}catch(error){say(error.message);}finally{if(button)button.disabled=false;}
  });
};
const reset = () => {
  session=selected=auditPage=null;
  $('authentication').hidden=false;
  $('workbench').hidden=$('logout').hidden=$('approval').hidden=$('export').hidden=true;
  $('identity').textContent='Protocol review';
  $('draft-detail').textContent='Select a draft to inspect its requirements, coverage and scripts.';
  $('note').value='';
  $('events').replaceChildren();
};
const table = (where, headings, rows) => {
  const grid=put(where,'table');
  const header=put(put(grid,'thead'),'tr');
  headings.forEach(h=>{put(header,'th',h).scope='col';});
  const body=put(grid,'tbody');
  rows.forEach(row=>{const line=put(body,'tr');row.forEach(item=>put(line,'td',item));});
};
async function refresh(){
  const drafts=await request('/drafts');
  $('drafts').replaceChildren();
  drafts.forEach(draft=>{
    const button=put(put($('drafts'),'li'),'button',`#${draft.id} · ${draft.title} · ${draft.approved?'Approved':'Pending'}`);
    if(selected?.id===draft.id) button.setAttribute('aria-current','true');
    button.onclick=()=>loadDraft(draft.id).catch(error=>say(error.message));
  });
  if(!drafts.length)put($('drafts'),'li','No drafts yet.');
  if(session.role==='Author'){
    $('saved-urs').replaceChildren();
    for(const urs of await request('/urs'))option($('saved-urs'),urs.id,`#${urs.id} · ${urs.title}`);
    $('regenerate').hidden=!$('saved-urs').options.length;
  }
}
async function loadDraft(id){
  const draft=await request('/drafts/'+id);
  selected=draft;
  const panel=$('draft-detail');
  panel.replaceChildren();
  put(panel,'h3',`#${id} · ${draft.title}`);
  put(panel,'p',`${draft.mode} · ${draft.model || 'Rules engine'} · prompt ${draft.prompt_version} · ${draft.created}`);
  put(panel,'p',`Requirements without tests: ${draft.coverage.missing_tests.join(', ') || 'None'}. Tests without requirements: ${draft.coverage.orphan_tests.join(', ') || 'None'}.`);
  const risks=new Map(draft.risks.map(r=>[r.ref,r]));
  table(panel,['Requirement','Acceptance','Risk','Tests'],draft.requirements.map(r=>[
    r.ref+' · '+r.title,r.acceptance,`${risks.get(r.ref)?.priority}: ${risks.get(r.ref)?.rationale}`,
    draft.scripts.filter(t=>t.ref===r.ref).map(t=>t.test_id).join(', ')
  ]));
  for(const test of draft.scripts){
    const details=put(panel,'details');
    put(details,'summary',test.test_id+' · '+test.scenario);
    const list=put(details,'ol');
    test.instructions.forEach(step=>put(list,'li',step));
    put(details,'p','Expected: '+test.expected);
  }
  if(draft.approval)put(panel,'p',`Approved by ${draft.approval.reviewer} at ${draft.approval.at}. ${draft.approval.note}`);
  $('approval').hidden=Boolean(draft.approval)||session.role!=='QA Reviewer';
  $('export').hidden=!draft.approval;
  $('note').value='';
  await refresh();
}
handle('login','submit',async e=>{
  session=await request('/login','POST',Object.fromEntries(new FormData(e.target)));
  e.target.reset();
  $('authentication').hidden=true;
  $('workbench').hidden=$('logout').hidden=false;
  $('identity').textContent=session.username+' · '+session.role;
  $('author').hidden=session.role!=='Author';
  $('audit').hidden=session.role==='Author';
  if(session.role==='Author'){
    const samples=await request('/samples');
    $('sample').replaceChildren();
    Object.entries(samples).forEach(([name,urs])=>option($('sample'),name,urs.title));
    $('sample').onchange=()=>{$('urs').value=JSON.stringify(samples[$('sample').value],null,2);};
    $('sample').onchange();
  }
  await refresh();
  say('Signed in.');
});
handle('logout','click',async()=>{await request('/logout','POST');reset();say('Signed out.');});
handle('refresh','click',refresh);
async function generate(urs_id){
  const draft=await request('/drafts/generate','POST',{urs_id});
  await loadDraft(draft.id);
  say('Draft saved · '+draft.mode);
}
handle('generate','submit',async()=>{
  const urs=await request('/urs','POST',JSON.parse($('urs').value));
  await refresh();
  await generate(urs.id);
});
handle('regenerate','submit',()=>generate(Number($('saved-urs').value)));
handle('approval','submit',async()=>{
  const draft=selected;
  await request(`/drafts/${draft.id}/approve`,'POST',{digest:draft.digest,note:$('note').value});
  await loadDraft(draft.id);
  say('Approval recorded.');
});
handle('export','click',async()=>{
  const blob=await request(`/drafts/${selected.id}/protocol.pdf`);
  const url=URL.createObjectURL(blob);
  const a=document.createElement('a');
  a.href=url;
  a.download=`protocol-${selected.id}.pdf`;
  a.click();
  setTimeout(()=>URL.revokeObjectURL(url),2000);
  say('Approved protocol downloaded.');
});
async function events(more){
  const query=new URLSearchParams();
  if(more && auditPage)query.set('after',auditPage);
  for(const field of ['start','end']){
    if($(field).value)query.set(field,new Date($(field).value+'Z').toISOString());
  }
  const audit=await request('/audit?'+query);
  auditPage=audit.next;
  $('more').hidden=!auditPage;
  if(!more)$('events').replaceChildren();
  for(const event of audit.events){
    const details=put($('events'),'details');
    put(details,'summary',`#${event.sequence} · ${event.at} · ${event.actor} · ${event.action}`);
    put(details,'pre',JSON.stringify(event.details,null,2));
  }
  say(`${audit.events.length} event(s) in this page.`);
}
handle('filter','submit',()=>events(false));
handle('more','click',()=>events(true));
handle('verify','click',async()=>{
  const result=await request('/audit/verify');
  say(result.valid ? `Audit chain verified · ${result.count} events` : `Audit integrity failed at event ${result.failed_sequence}`);
});
