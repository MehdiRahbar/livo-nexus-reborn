'use strict';
const $=id=>document.getElementById(id);
let token='',report=null,current=null,busy=false,pdfAvailable=false,pending=null,lastPage='overview',catalogData=[],hasObservations=false;

const DEFAULT_WORKFLOWS={
  csv:{id:'csv',title:'Sales CSV → verified report',hint:'Required header: item,amount_cents. Up to 2,000 rows, integers up to 9 digits (negatives allowed), max 128 KB.',example:'item,amount_cents\nTea,100\nCoffee,250\nTea,-25\n'},
  text:{id:'text',title:'Text analysis → verified report',hint:'UTF-8 plain text: up to 16,000 words, max 128 characters per word, max 128 KB.',example:'LIVO Nexus Reborn keeps the outcome when a provider fails.'},
  config:{id:'config',title:'Config audit → verified report',hint:'JSON object with service, environment (production|staging|development), timeout_ms, max_retries, tls_enabled, endpoints, allowed_tools.',example:'{\n  "service": "receipt-worker",\n  "environment": "production",\n  "timeout_ms": 4500,\n  "max_retries": 2,\n  "tls_enabled": true,\n  "endpoints": ["https://api.internal/audit"],\n  "allowed_tools": ["read_ledger", "emit_receipt"],\n  "debug": false\n}\n'}
};

const DEFAULT_PROVIDERS={
  csv_clean:{id:'csv_clean',kind:'csv',label:'CSV Normalizer & Validator',role:'Required prep',requires:['csv'],produces:'rows',cost:1,description:'Validates header/rows and converts CSV lines into canonical JSON rows.'},
  csv_jinja_direct:{id:'csv_jinja_direct',kind:'csv',label:'Primary Jinja Sales Renderer',role:'Primary',requires:['rows'],produces:'sales_html',cost:1,description:'Computes sales totals and renders verified HTML directly via Jinja2.'},
  csv_sqlite_summary:{id:'csv_sqlite_summary',kind:'csv',label:'SQLite Sales Aggregator',role:'Fallback step 1',requires:['rows'],produces:'sales_stats',cost:2,description:'Aggregates cleaned rows inside an isolated in-memory SQLite query.'},
  csv_render:{id:'csv_render',kind:'csv',label:'Canonical Sales HTML Writer',role:'Fallback step 2',requires:['sales_stats'],produces:'sales_html',cost:2,description:'Formats sales statistics into canonical HTML without Jinja2.'},
  text_clean:{id:'text_clean',kind:'text',label:'UTF-8 Word Tokenizer',role:'Required prep',requires:['text'],produces:'words',cost:1,description:'Normalizes UTF-8 text into bounded lowercase Unicode word tokens.'},
  text_direct:{id:'text_direct',kind:'text',label:'Primary Direct Text Report',role:'Primary',requires:['words'],produces:'text_html',cost:1,description:'Computes word counts and renders verified HTML directly from tokens.'},
  text_summary:{id:'text_summary',kind:'text',label:'Standalone Text Aggregator',role:'Fallback step 1',requires:['words'],produces:'text_stats',cost:2,description:'Computes word count, unique count, and longest word metrics as JSON.'},
  text_render:{id:'text_render',kind:'text',label:'Canonical Text HTML Writer',role:'Fallback step 2',requires:['text_stats'],produces:'text_html',cost:2,description:'Renders text summary statistics into canonical verified HTML.'},
  config_parse:{id:'config_parse',kind:'config',label:'Config Schema Normalizer',role:'Required prep',requires:['config'],produces:'config_entries',cost:1,description:'Validates required deployment config fields, bounds, and URLs into canonical JSON.'},
  config_direct_audit:{id:'config_direct_audit',kind:'config',label:'Primary Jinja Config Auditor',role:'Primary',requires:['config_entries'],produces:'config_html',cost:1,description:'Evaluates 5 compliance rules directly via Jinja2 into verified audit HTML.'},
  config_policy_eval:{id:'config_policy_eval',kind:'config',label:'Standalone Compliance Evaluator',role:'Fallback step 1',requires:['config_entries'],produces:'config_findings',cost:2,description:'Independently evaluates TLS, timeout, retries, HTTPS, and tool safety checks.'},
  config_render:{id:'config_render',kind:'config',label:'Canonical Audit HTML Writer',role:'Fallback step 2',requires:['config_findings'],produces:'config_html',cost:2,description:'Renders structured config findings into canonical audit HTML without Jinja2.'}
};

const WORKFLOWS=Object.assign({},DEFAULT_WORKFLOWS);
const pages={overview:'Overview',demo:'Live proof',execute:'Workflows',lab:'Recovery lab',graph:'Execution graph',evidence:'Evidence vault',intelligence:'Intelligence',review:'Approvals',policy:'Execution policy',providers:'Provider permissions'};
const proPages=new Set(['policy','providers','lab','graph','intelligence']);
const PREF_KEY='livo.nexus.proPrefs.v1:'+(location.host||'local');

function toolMeta(id){return catalogData.find(t=>t.id===id)||DEFAULT_PROVIDERS[id]||{id,label:id,role:'Provider',kind:'',requires:[],produces:'',cost:'—',description:''};}
function friendlyTool(id){const m=toolMeta(id);return m.label&&m.label!==id?`${m.label} (${id})`:id;}
function knownProviderIds(){const ids=catalogData.length?catalogData.map(t=>t.id):Object.keys(DEFAULT_PROVIDERS);return ids;}
function workflowTitle(k){return WORKFLOWS[k]?.title||k;}

function setPro(open){$('pro-nav').hidden=!open;$('workspace-switch').setAttribute('aria-expanded',String(open));$('switch-symbol').textContent=open?'−':'+';}
$('workspace-switch').addEventListener('click',()=>setPro($('pro-nav').hidden));

function line(parent,tag,value,cls){const e=document.createElement(tag);e.textContent=value;if(cls)e.className=cls;parent.append(e);return e;}
function clearInlineError(){const box=$('input-error');box.hidden=true;box.textContent='';$('source').removeAttribute('aria-invalid');$('source').setAttribute('aria-describedby','input-hint');}
function showInlineError(msg){const box=$('input-error');box.textContent=msg;box.hidden=false;$('source').setAttribute('aria-invalid','true');$('source').setAttribute('aria-describedby','input-hint input-error');box.scrollIntoView({block:'nearest',behavior:'smooth'});box.focus();}
function clearReuseBanner(){const b=$('reuse-banner');b.hidden=true;b.textContent='';}

function route(){
  const rawHash=location.hash.slice(1);
  if(rawHash==='main'){
    for(const v of document.querySelectorAll('[data-view]'))v.hidden=v.dataset.view!==lastPage;
    for(const a of document.querySelectorAll('[data-page]')){if(a.dataset.page===lastPage)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');}
    $('crumb').textContent=pages[lastPage];document.title='LIVO Nexus Reborn — '+pages[lastPage];
    return;
  }
  const page=Object.hasOwn(pages,rawHash)?rawHash:'overview';
  lastPage=page;
  if(proPages.has(page))setPro(true);
  for(const v of document.querySelectorAll('[data-view]'))v.hidden=v.dataset.view!==page;
  for(const a of document.querySelectorAll('[data-page]')){if(a.dataset.page===page)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');}
  $('crumb').textContent=pages[page];document.title='LIVO Nexus Reborn — '+pages[page];
  if(page==='evidence'&&token)refreshHistory();
}

function status(text,state=''){$('status').textContent=text;$('status').dataset.state=state;}

function renderKindOptions(){
  const sel=$('kind'),prev=sel.value;
  sel.replaceChildren(...Object.values(WORKFLOWS).map(w=>new Option(w.title,w.id)));
  if(Object.hasOwn(WORKFLOWS,prev))sel.value=prev;
}

function renderProvidersUI(){
  const host=$('provider-options');host.replaceChildren();
  const list=catalogData.length?catalogData:Object.values(DEFAULT_PROVIDERS);
  for(const wf of Object.values(WORKFLOWS)){
    const groupTools=list.filter(t=>(t.kind||'')===wf.id);
    if(!groupTools.length)continue;
    const group=line(host,'fieldset','','provider-group');
    line(group,'legend',wf.title.split('→')[0].trim());
    for(const t of groupTools){
      const label=line(group,'label','','toggle');
      const input=document.createElement('input');
      input.type='checkbox';input.checked=true;input.value=t.id;
      input.addEventListener('change',savePrefs);
      const wrap=document.createElement('span');
      const strong=line(wrap,'strong',t.label||t.id);
      if(t.role)line(wrap,'span',t.role,'role-tag');
      line(wrap,'code',t.id,'route-id');
      if(t.description)line(wrap,'small',t.description);
      label.append(input,wrap);
    }
  }
}

function renderFaultCheckboxes(kind){
  const host=$('fault-list');host.replaceChildren();
  const list=(catalogData.length?catalogData:Object.values(DEFAULT_PROVIDERS)).filter(t=>(t.kind||'')===kind);
  for(const t of list){
    const label=line(host,'label','','toggle');
    const cb=document.createElement('input');
    cb.type='checkbox';cb.value=t.id;cb.name='fault';cb.disabled=busy||!$('controlled').checked;
    const wrap=document.createElement('span');
    line(wrap,'strong',t.label||t.id);
    if(t.role)line(wrap,'span',t.role,'role-tag');
    line(wrap,'code',t.id,'route-id');
    if(t.description)line(wrap,'small',t.description);
    label.append(cb,wrap);
  }
}

function setKind(load=true){
  const k=$('kind').value;
  if(load&&WORKFLOWS[k])$('source').value=WORKFLOWS[k].example;
  clearInlineError();
  renderFaultCheckboxes(k);
  $('input-hint').textContent=WORKFLOWS[k]?.hint||'';
  $('lab-workflow').textContent='Current workflow: '+workflowTitle(k);
}

function syncControls(){
  $('run-demo').disabled=!token||busy||!!pending;
  $('refresh-inbox').disabled=!token||busy;
  $('run').disabled=!token||busy||!!pending;
  $('run-lab').disabled=!token||busy||!!pending||!$('controlled').checked;
  for(const cb of document.querySelectorAll('#fault-list input'))cb.disabled=busy||!$('controlled').checked;
  $('save').disabled=busy||!current?.success||report===null;
  $('save-pdf').disabled=busy||!current?.success||!pdfAvailable||report===null;
  $('refresh-history').disabled=!token||busy;
  for(const id of ['kind','source','adaptive','controlled','sample','policy-mode','max-calls','max-units','use-custom','reset-policy'])$(id).disabled=busy||!!pending;
  for(const e of document.querySelectorAll('[name=preset],#provider-options input'))e.disabled=busy||!!pending;
  $('approve').disabled=busy||!pending;$('reject').disabled=busy||!pending;
}

function renderIntelligence(tools,weightsMap,fromActiveRun){
  const tbody=$('weights');tbody.replaceChildren();
  const rows=tools||[];
  for(const t of rows){
    const meta=toolMeta(t.id);
    const tr=line(tbody,'tr','');
    const tdName=document.createElement('td');
    line(tdName,'strong',meta.label||t.id);
    line(tdName,'code',' '+t.id,'route-id');
    if(meta.description)line(tdName,'div',meta.description,'muted');
    tr.append(tdName);
    line(tr,'td',meta.role||'Provider');
    line(tr,'td',(t.requires||[]).join(', ')||'—');
    line(tr,'td',t.produces||'—');
    line(tr,'td',String(t.cost));
    const eff=weightsMap&&Object.hasOwn(weightsMap,t.id)?String(weightsMap[t.id]):`${t.cost} (baseline)`;
    line(tr,'td',eff);
  }
  const note=$('intelligence-note');
  if(!rows.length){
    note.textContent='Catalog metadata unavailable until connected to workspace.';
  }else if(fromActiveRun){
    note.textContent='Showing goal-scoped catalog and live effective planning weights from the current execution.';
  }else if(hasObservations){
    note.textContent='Loaded live workspace catalog from engine. Execute or inspect a workflow to see per-run effective planning weights.';
  }else{
    note.textContent='No execution observations recorded yet in this workspace; effective planning costs equal base costs.';
  }
}

function reset(){
  current=null;report=null;$('outcome').textContent='Executing…';
  $('integrity-warning').hidden=true;$('integrity-warning').textContent='';
  for(const k of ['calls','blocked','artifacts'])$(k).textContent='—';
  for(const k of ['lineage','graph-nodes','trace','receipts','report-summary','decisions','capgraph'])$(k).replaceChildren();
  line($('lineage'),'p','Waiting for execution evidence.','empty');
  line($('report-summary'),'p','No verified output yet.','empty');
  $('node-detail').textContent='Select an artifact node.';$('report').textContent='No verified output yet.';$('runid').textContent='';
  syncControls();
}

const ns='http://www.w3.org/2000/svg';
function svg(tag,attrs,parent){const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));if(parent)parent.append(e);return e;}

function drawGraph(v){
  const host=$('lineage');host.replaceChildren();$('graph-nodes').replaceChildren();
  const by=new Map(v.artifacts.map(a=>[a.kind,a])),depth=new Map(),pendingSet=new Set(by.keys());
  while(pendingSet.size){
    const ready=[...pendingSet].filter(k=>by.get(k).depends_on.every(d=>depth.has(d.kind)));
    if(!ready.length)break;
    for(const k of ready){depth.set(k,Math.max(0,...by.get(k).depends_on.map(d=>depth.get(d.kind)+1)));pendingSet.delete(k);}
  }
  for(const k of pendingSet)depth.set(k,0);
  const counts=new Map(),pos=new Map();
  for(const k of [...by.keys()].sort((a,b)=>depth.get(a)-depth.get(b)||a.localeCompare(b))){
    const d=depth.get(k),n=counts.get(d)||0;pos.set(k,[18+d*184,20+n*78]);counts.set(d,n+1);
  }
  if(!pos.size){line(host,'p','No recorded artifacts.','empty');return;}
  const w=Math.max(...[...pos.values()].map(p=>p[0]))+172,h=Math.max(...[...pos.values()].map(p=>p[1]))+66;
  const root=svg('svg',{viewBox:`0 0 ${w} ${h}`,width:w,height:h,role:'group','aria-label':'Recorded artifact dependency graph'},host);
  const defs=svg('defs',{},root),marker=svg('marker',{id:'arrow',markerWidth:7,markerHeight:7,refX:6,refY:3,orient:'auto'},defs);
  svg('path',{d:'M0 0L6 3L0 6Z',fill:'#929daf'},marker);
  for(const [k,a] of by){
    const [x,y]=pos.get(k);
    for(const d of a.depends_on){
      if(!pos.has(d.kind))continue;
      const [dx,dy]=pos.get(d.kind);
      svg('path',{d:`M${dx+154} ${dy+24} L${x} ${y+24}`,class:'graph-edge','marker-end':'url(#arrow)'},root);
    }
  }
  function select(k){
    for(const g of root.querySelectorAll('.graph-node'))g.classList.toggle('selected',g.dataset.kind===k);
    for(const b of $('graph-nodes').children)b.setAttribute('aria-pressed',String(b.dataset.kind===k));
    const a=by.get(k),d=$('node-detail');d.replaceChildren();const dl=line(d,'dl','');
    for(const [name,val] of [['Artifact',k],['Producer',a.producer?friendlyTool(a.producer):'Trusted input'],['Hash integrity',a.intact?'Intact':'Not intact'],['Dependencies',a.depends_on.map(x=>x.kind).join(', ')||'Root input']]){line(dl,'dt',name);line(dl,'dd',val);}
    line(dl,'dt','SHA-256');line(dl,'code',a.sha256);
  }
  for(const [k,[x,y]] of pos){
    const g=svg('g',{class:'graph-node','data-kind':k,tabindex:0,role:'button','aria-label':'Inspect '+k},root);
    svg('rect',{x,y,width:154,height:48,rx:8},g);
    svg('text',{x:x+77,y:y+28,'text-anchor':'middle'},g).textContent=k;
    g.addEventListener('click',()=>select(k));
    g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();select(k);}});
    const b=line($('graph-nodes'),'button',k,'secondary');b.type='button';b.dataset.kind=k;b.addEventListener('click',()=>select(k));
  }
  select(pos.keys().next().value);
}

function drawCapabilityGraph(v){
  const host=$('capgraph');host.replaceChildren();
  const tools=(v.catalog||[]).filter(t=>t&&t.id&&t.produces);
  if(!tools.length){line(host,'p','No provider catalog recorded for this run.','empty');return;}
  const producers=new Map();for(const t of tools){if(!producers.has(t.produces))producers.set(t.produces,[]);producers.get(t.produces).push(t);}
  const caps=new Set();for(const t of tools){caps.add(t.produces);for(const n of t.requires||[])caps.add(n);}
  const level=new Map();for(const c of caps)if(!producers.has(c))level.set('c:'+c,0);
  for(let pass=0;pass<12;pass++){
    for(const t of tools){
      const req=(t.requires||[]).map(n=>level.get('c:'+n));
      if(req.some(x=>x===undefined))continue;
      const lt=Math.max(0,...req)+1;level.set('t:'+t.id,lt);
      const lc=level.get('c:'+t.produces);if(lc===undefined||lc<lt+1)level.set('c:'+t.produces,lt+1);
    }
  }
  const cols=new Map();for(const [k,l] of level){if(!cols.has(l))cols.set(l,[]);cols.get(l).push(k);}
  const pos=new Map(),W=150,H=40,GX=36,GY=22;
  for(const [l,ks] of cols){ks.sort();ks.forEach((k,i)=>pos.set(k,[16+l*(W+GX),16+i*(H+GY)]));}
  if(!pos.size){line(host,'p','Capability graph could not be laid out.','empty');return;}
  const w=Math.max(...[...pos.values()].map(p=>p[0]))+W+16,h=Math.max(...[...pos.values()].map(p=>p[1]))+H+16;
  const root=svg('svg',{viewBox:`0 0 ${w} ${h}`,width:w,height:h,role:'img','aria-label':'Capability graph: providers, required and produced capabilities, and which providers ran or failed'},host);
  const defs=svg('defs',{},root),mk=svg('marker',{id:'caparrow',markerWidth:7,markerHeight:7,refX:6,refY:3,orient:'auto'},defs);svg('path',{d:'M0 0L6 3L0 6Z',fill:'#929daf'},mk);
  const edge=(a,b)=>{const p=pos.get(a),q=pos.get(b);if(!p||!q)return;svg('path',{d:`M${p[0]+W} ${p[1]+H/2} L${q[0]} ${q[1]+H/2}`,class:'graph-edge','marker-end':'url(#caparrow)'},root);};
  for(const t of tools){for(const n of t.requires||[])edge('c:'+n,'t:'+t.id);edge('t:'+t.id,'c:'+t.produces);}
  const ran=new Set((v.trace||[]).filter(x=>x[1]==='PASS').map(x=>x[0])),blocked=new Set(v.blocked||[]);
  for(const c of caps){const p=pos.get('c:'+c);if(!p)continue;const g=svg('g',{class:'cap-node'},root);svg('rect',{x:p[0],y:p[1],width:W,height:H,rx:20},g);svg('text',{x:p[0]+W/2,y:p[1]+H/2+4,'text-anchor':'middle'},g).textContent=c;}
  for(const t of tools){
    const p=pos.get('t:'+t.id);if(!p)continue;
    const state=blocked.has(t.id)?'blocked':ran.has(t.id)?'used':'idle';
    const g=svg('g',{class:'tool-node tool-'+state},root);
    const title=svg('title',{},g);title.textContent=`${friendlyTool(t.id)} · cost ${t.cost} · ${state==='used'?'ran':state==='blocked'?'failed or blocked':'not needed'}`;
    svg('rect',{x:p[0],y:p[1],width:W,height:H,rx:6},g);
    svg('text',{x:p[0]+W/2,y:p[1]+17,'text-anchor':'middle'},g).textContent=t.id.length>22?t.id.slice(0,21)+'…':t.id;
    svg('text',{x:p[0]+W/2,y:p[1]+32,'text-anchor':'middle',class:'tool-cost'},g).textContent='cost '+t.cost;
  }
}

function display(r){
  const v=r.view;current=v;report=r.report;
  const tampered=Boolean(r.tampered);
  if(tampered){
    $('outcome').textContent='Integrity blocked';
    $('integrity-warning').textContent=r.status_reason||'Verified HTML report was altered or missing on disk; HTML and PDF exports are disabled.';
    $('integrity-warning').hidden=false;
  }else{
    $('integrity-warning').hidden=true;$('integrity-warning').textContent='';
    $('outcome').textContent=v.success?'Verified':pending?'Awaiting approval':(r.status_label||'Stopped without report');
  }
  $('calls').textContent=v.calls.length;$('blocked').textContent=v.blocked.length;$('artifacts').textContent=v.artifacts.length;
  drawGraph(v);drawCapabilityGraph(v);
  $('trace').replaceChildren();for(const [t,s] of v.trace)line($('trace'),'li',friendlyTool(t)+' — '+s,s==='PASS'?'pass':'fail');
  renderIntelligence(v.catalog,v.weights,true);
  $('decisions').replaceChildren();
  for(const d of v.decisions||[])line($('decisions'),'li',d.event+' · '+d.route.map(friendlyTool).join(' → '));
  if(!(v.decisions||[]).length)line($('decisions'),'li','No route decisions recorded.');
  $('receipts').replaceChildren();
  for(const a of v.artifacts){
    const item=line($('receipts'),'article','','receipt');
    line(item,'strong',a.kind);
    line(item,'p','Producer: '+(a.producer?friendlyTool(a.producer):'Trusted input')+' · Depends on: '+(a.depends_on.map(d=>d.kind).join(', ')||'None'));
    line(item,'code','SHA-256: '+a.sha256);
  }
  $('report-summary').replaceChildren();
  if(report&&v.success&&!tampered){
    const doc=new DOMParser().parseFromString(report,'text/html');
    for(const row of doc.querySelectorAll('tr')){
      if(!row.querySelector('th'))continue;
      const card=line($('report-summary'),'article','');
      line(card,'small',row.querySelector('th')?.textContent||'');
      line(card,'strong',row.querySelector('td')?.textContent||'');
    }
  }else{
    line($('report-summary'),'p',tampered?'Export blocked: failed report integrity verification.':'No verified output.','empty');
  }
  $('report').textContent=(report&&!tampered)?report:(tampered?'Verified report hidden because integrity verification failed.':'No verified output.');
  $('runid').textContent='Run '+v.run_id+' · '+v.profile+(v.error?' · '+v.error:'');
  if(tampered)status('Report integrity verification failed','error');
  else status(pending?'Awaiting your approval':v.success?'Verified by independent checker':(v.error||r.status_reason||'No verified output'),pending?'':v.success?'success':'error');
  syncControls();
}

const OFFLINE_MSG='Engine offline. Restart the local server (python -m nexus.studio …), then reload this page. Pending approvals are kept.';
function markOffline(){$('mode').textContent='OFFLINE';$('mode-top').textContent='OFFLINE';$('engine-note').textContent='Not connected';}
async function request(path,data){
  let res;
  try{res=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Nexus-Token':token},body:JSON.stringify(data)});}
  catch(_){markOffline();throw new Error(OFFLINE_MSG);}
  if(!res.ok){let e={};try{e=await res.json();}catch(_){}throw new Error(e.error||('Request failed (HTTP '+res.status+')'));}
  return res;
}

function badgeClass(kind){
  if(kind==='verified')return 'status-badge badge-verified';
  if(kind==='stopped_by_user'||kind==='expired')return 'status-badge badge-stopped';
  if(kind==='legacy_unknown')return 'status-badge badge-legacy';
  return 'status-badge badge-failed';
}

function prepareNewFromHistory(workflowId){
  if(workflowId==='guardian'){location.hash='missions';return;}
  clearInlineError();
  if(workflowId&&Object.hasOwn(WORKFLOWS,workflowId))$('kind').value=workflowId;
  setKind(false);
  $('source').value='';
  const b=$('reuse-banner');
  b.textContent='Saved runs are never replayed. Their input stays only in the local workspace graph and is not loaded back here. Enter your input or click "Load example", then execute under your active policy.';
  b.hidden=false;
  location.hash='execute';
  // The Workflows view is shown by the next hashchange; move focus after it is visible.
  setTimeout(()=>$('source').focus(),50);
}

async function inspectSavedRun(rid){
  if(!token||busy)return;
  busy=true;syncControls();status('Loading saved run receipts…');
  try{
    const res=await request('/api/run/inspect',{run_id:rid});
    const data=await res.json();
    pending=null;$('review-empty').hidden=false;$('review-panel').hidden=true;$('approval-count').hidden=true;
    display(data);
    location.hash='evidence';
  }catch(e){status(e.message,'error');}
  finally{busy=false;syncControls();}
}

async function refreshHistory(){
  if(!token)return;
  try{
    const r=await request('/api/history',{}),data=await r.json();
    const host=$('history');host.replaceChildren();
    if(!data.runs.length)line(host,'p','No archived runs.','muted');
    for(const v of data.runs){
      const row=line(host,'article','','history-row');
      const main=line(row,'div','','history-main');
      const kind=v.status_kind||(v.success?'verified':'legacy_unknown');
      const label=v.status_label||(v.success?'Verified':'Stopped / failed (legacy)');
      const head=line(main,'div','');
      line(head,'span',label,badgeClass(kind));
      line(head,'strong',`${v.goal} · ${v.calls_count??'?'} call(s)`);
      if(v.status_reason)line(main,'p',v.status_reason);
      line(main,'code',`${v.run_id} · ${v.mode} · ${v.profile}`);
      const acts=line(row,'div','','history-actions');
      const openBtn=line(acts,'button','Inspect saved run','secondary');
      openBtn.type='button';
      openBtn.addEventListener('click',()=>inspectSavedRun(v.run_id));
      if(v.workflow_id){
        const prepBtn=line(acts,'button','Prepare new run','secondary');
        prepBtn.type='button';
        prepBtn.addEventListener('click',()=>prepareNewFromHistory(v.workflow_id));
      }
    }
  }catch(e){$('history').textContent=e.message;}
}

function savePrefs(){
  try{
    const calls=Number($('max-calls').value),units=Number($('max-units').value);
    const known=new Set(knownProviderIds());
    const excluded=[...document.querySelectorAll('#provider-options input:not(:checked)')].map(e=>e.value).filter(id=>known.has(id));
    const prefs={
      v:1,
      mode:$('policy-mode').value==='review'?'review':'auto',
      adaptive:Boolean($('adaptive').checked),
      max_calls:Number.isInteger(calls)&&calls>=1&&calls<=20?calls:12,
      max_units:Number.isInteger(units)&&units>=1&&units<=100?units:24,
      excluded
    };
    localStorage.setItem(PREF_KEY,JSON.stringify(prefs));
    $('policy-note').textContent='Saved to local browser preferences (Custom policy only; Essential presets unaffected).';
  }catch(_){}
}

function loadPrefs(){
  try{
    const raw=localStorage.getItem(PREF_KEY);if(!raw)return;
    const p=JSON.parse(raw);
    if(!p||p.v!==1)return;
    if(p.mode==='auto'||p.mode==='review')$('policy-mode').value=p.mode;
    if(typeof p.adaptive==='boolean')$('adaptive').checked=p.adaptive;
    if(Number.isInteger(p.max_calls)&&p.max_calls>=1&&p.max_calls<=20)$('max-calls').value=String(p.max_calls);
    if(Number.isInteger(p.max_units)&&p.max_units>=1&&p.max_units<=100)$('max-units').value=String(p.max_units);
    if(Array.isArray(p.excluded)){
      const exc=new Set(p.excluded);
      for(const cb of document.querySelectorAll('#provider-options input'))cb.checked=!exc.has(cb.value);
    }
    $('custom-preset').hidden=false;
    $('policy-note').textContent='Restored saved Custom policy preferences from local browser storage.';
  }catch(_){}
}

function resetPrefs(){
  $('policy-mode').value='auto';
  $('adaptive').checked=true;
  $('max-calls').value='12';
  $('max-units').value='24';
  for(const cb of document.querySelectorAll('#provider-options input'))cb.checked=true;
  try{localStorage.removeItem(PREF_KEY);}catch(_){}
  if(document.querySelector('[name=preset][value=custom]').checked)document.querySelector('[name=preset][value=balanced]').checked=true;
  $('policy-note').textContent='Custom preferences reset to defaults.';
}

function customPolicy(){
  const calls=$('max-calls'),units=$('max-units');
  if(!calls.checkValidity()||!units.checkValidity())throw new Error('Check call budget (1–20) and cost unit budget (1–100).');
  return {
    mode:$('policy-mode').value,
    adaptive:$('adaptive').checked,
    max_calls:Number(calls.value),
    max_units:Number(units.value),
    excluded:[...document.querySelectorAll('#provider-options input:not(:checked)')].map(e=>e.value)
  };
}

function selectedPolicy(){
  const preset=document.querySelector('[name=preset]:checked').value;
  return preset==='custom'?customPolicy():preset;
}

function renderResult(r){
  pending=r.status==='awaiting_approval'?{run_id:r.view.run_id,ticket:r.proposal.ticket}:null;
  display(r);
  $('review-empty').hidden=!!pending;$('review-panel').hidden=!pending;$('approval-count').hidden=!pending;
  if(pending){
    const p=r.proposal;
    $('review-reason').textContent=p.reason==='recovery'?'RECOVERY ROUTE · APPROVAL REQUIRED':'INITIAL ROUTE · APPROVAL REQUIRED';
    const ctx=$('recovery-context');
    if(p.reason==='recovery'&&Array.isArray(p.failure_details)&&p.failure_details.length){
      ctx.replaceChildren();
      line(ctx,'strong','Why recovery was triggered: ');
      line(ctx,'span',p.failure_details.map(d=>`${friendlyTool(d.tool)} — ${d.reason}`).join('; '));
      ctx.hidden=false;
    }else{ctx.hidden=true;ctx.textContent='';}
    $('review-route').replaceChildren();for(const id of p.route)line($('review-route'),'li',friendlyTool(id));
    $('review-cost').textContent=p.route_units;$('review-calls').textContent=p.remaining_calls;$('review-units').textContent=p.remaining_units;
    location.hash='review';
  }else{
    location.hash='evidence';
  }
  syncControls();
}

async function execute(lab){
  if(busy||pending||!token||lab&&!$('controlled').checked)return;
  clearInlineError();clearReuseBanner();
  let policy;
  try{policy=selectedPolicy();}catch(e){status(e.message,'error');location.hash='policy';return;}
  const fail=lab?[...document.querySelectorAll('#fault-list input:checked')].map(c=>c.value):[];
  const bytes=new TextEncoder().encode($('source').value).length;
  if(bytes>128000){
    // Same limit the server enforces; checking here avoids a transport reset for very large pastes.
    const msg=`Input is ${bytes.toLocaleString('en-US')} bytes, exceeding the 128,000-byte (128 KB) limit.`;
    status(msg,'error');location.hash='execute';showInlineError(msg);return;
  }
  const req={kind:$('kind').value,input:$('source').value,fail,controlled:lab,policy};
  busy=true;reset();status('Running actual local tools…');
  try{
    const res=await request('/api/guided/start',req);
    renderResult(await res.json());
    hasObservations=true;
  }catch(e){
    status(e.message,'error');$('outcome').textContent='Input rejected';
    if(!lab){location.hash='execute';showInlineError(e.message);}
  }finally{busy=false;syncControls();refreshInbox(false);}
}

async function decide(approve){
  if(busy||!pending)return;
  busy=true;syncControls();
  try{const res=await request('/api/guided/decide',{...pending,approve});renderResult(await res.json());hasObservations=true;}
  catch(e){status(e.message,'error');}
  finally{busy=false;syncControls();refreshInbox(false);}
}

$('approve').addEventListener('click',()=>decide(true));
$('reject').addEventListener('click',()=>decide(false));
$('use-custom').addEventListener('click',()=>{
  try{
    customPolicy();savePrefs();
    $('custom-preset').hidden=false;
    document.querySelector('[name=preset][value=custom]').checked=true;
    $('policy-note').textContent='Custom policy applied and saved locally for your next workflow.';
    location.hash='execute';
  }catch(e){$('policy-note').textContent=e.message;}
});
$('reset-policy').addEventListener('click',resetPrefs);
for(const id of ['policy-mode','adaptive','max-calls','max-units'])$(id).addEventListener('change',savePrefs);

function download(blob,name){const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}

$('skip-link').addEventListener('click',()=>{setTimeout(()=>$('main').focus(),0);});
$('kind').addEventListener('change',()=>{clearReuseBanner();setKind();});
$('sample').addEventListener('click',()=>{clearReuseBanner();setKind();});
$('source').addEventListener('input',clearInlineError);
$('controlled').addEventListener('change',()=>{
  if(!$('controlled').checked)for(const cb of document.querySelectorAll('#fault-list input'))cb.checked=false;
  syncControls();
});
$('run').addEventListener('click',()=>execute(false));
$('run-lab').addEventListener('click',()=>execute(true));
$('refresh-history').addEventListener('click',refreshHistory);
$('save').addEventListener('click',()=>{if(current?.success&&report!==null)download(new Blob([report],{type:'text/html'}),'livo-nexus-verified-report.html');});
$('save-pdf').addEventListener('click',async()=>{if(!current?.success||!pdfAvailable)return;try{const r=await request('/api/pdf',{run_id:current.run_id});download(await r.blob(),'livo-nexus-verified-report.pdf');}catch(e){status(e.message,'error');}});
window.addEventListener('hashchange',route);

renderKindOptions();
renderProvidersUI();
setKind();
loadPrefs();
route();
renderIntelligence(Object.values(DEFAULT_PROVIDERS),null,false);
syncControls();

fetch('/api/config').then(r=>{if(!r.ok)throw new Error('Connection failed');return r.json();}).then(c=>{
  token=c.token;pdfAvailable=Boolean(c.pdf);hasObservations=Boolean(c.has_recent_history);
  $('mode').textContent=c.mode;$('mode-top').textContent=c.mode;
  $('engine-note').textContent=c.mode==='RELATE'?'Native graph workspace':'Test storage · not Relate';
  if(Array.isArray(c.workflows)&&c.workflows.length){
    for(const w of c.workflows)WORKFLOWS[w.id]=w;
    renderKindOptions();
  }
  if(Array.isArray(c.catalog)&&c.catalog.length){
    catalogData=c.catalog;
    renderProvidersUI();
    loadPrefs();
    renderFaultCheckboxes($('kind').value);
    renderIntelligence(catalogData,null,false);
  }
  setKind(false);
  status('Local engine ready','success');syncControls();
  if(location.hash==='#evidence')refreshHistory();
  refreshInbox(true);
}).catch(e=>status(e.message,'error'));

async function refreshInbox(restore){
  if(!token||busy)return;
  try{
    const data=await (await request('/api/guided/inbox',{})).json();
    const host=$('inbox-list');host.replaceChildren();
    for(const r of data.runs){
      const entry=line(host,'article','','receipt');
      line(entry,'strong',r.proposal.reason==='recovery'?'Recovery approval':'Initial approval');
      line(entry,'p',r.view.run_id+' · '+r.view.goal);
      const b=line(entry,'button','Open decision','secondary');b.type='button';
      b.addEventListener('click',()=>{if(!busy)renderResult(r);});
    }
    for(const r of data.unavailable)line(host,'p','Unavailable decision: '+r.run_id+' · '+r.reason,'fail');
    for(const id of data.interrupted_or_active)line(host,'p','Execution interrupted or active: '+id+' · no automatic replay.','muted');
    if(!host.children.length)line(host,'p','No outstanding decisions.','muted');
    $('approval-count').hidden=!data.runs.length;$('approval-count').textContent=data.runs.length;
    if(pending&&!data.runs.some(r=>r.view.run_id===pending.run_id&&r.proposal.ticket===pending.ticket)){
      pending=null;$('review-empty').hidden=false;$('review-panel').hidden=true;syncControls();
    }
    if(restore&&data.runs.length&&!pending)renderResult(data.runs[0]);
  }catch(e){$('inbox-list').textContent='Could not load inbox: '+e.message;if(e.message===OFFLINE_MSG)status(e.message,'error');}
}

$('refresh-inbox').addEventListener('click',()=>refreshInbox(true));

async function liveProof(){
  if(busy||pending||!token)return;
  busy=true;syncControls();const host=$('demo-results');host.replaceChildren();
  line(host,'p','Executing three real controlled workflows…','muted');
  try{
    const r=await(await request('/api/judge/demo',{})).json();
    host.replaceChildren();
    line(host,'p',r.mode+' · CONTROLLED EXPERIMENT','eyebrow');
    line(host,'h2',r.passed?'All proof checks passed':'Experiment did not meet every proof check');
    const cards=line(host,'div','','proof-grid');
    for(const [key,label] of Object.entries({normal:'Normal',repaired:'Rebuilt',unrecoverable:'No valid route'})){
      const result=r.cases[key],v=result.view,card=line(cards,'article','','proof-result');
      line(card,'small',label);
      line(card,'h3',v.success?'Verified report':'Stopped without report',v.success?'pass':'fail');
      line(card,'p',v.calls.length+' attempted calls · '+r.elapsed_ms[key]+' ms');
      for(const [tool,state] of v.trace)line(card,'p',friendlyTool(tool)+' — '+state,state==='PASS'?'pass':'fail');
      const b=line(card,'button','Inspect evidence','secondary');b.type='button';
      b.addEventListener('click',()=>{if(!busy){renderResult(result);location.hash='evidence';}});
    }
    const checks=line(host,'div','','proof-checks');
    for(const [key,label] of Object.entries({identical_report:'Reports are byte-identical',cleaned_once:'Healthy cleaning step ran once',no_invalid_report:'No false report when recovery impossible',normal_verified:'Normal result verified',repair_verified:'Rebuilt result verified',primary_failed:'Primary provider failure recorded'}))line(checks,'p',(r.checks[key]?'PASS · ':'FAIL · ')+label,r.checks[key]?'pass':'fail');
    if(r.report_sha256)line(host,'code','Verified sales report SHA-256 (identical across normal & rebuilt routes): '+r.report_sha256,'proof-hash');
    status(r.passed?'Live proof complete':'Proof checks failed',r.passed?'success':'error');
  }catch(e){
    host.replaceChildren();line(host,'p',e.message,'fail');status(e.message,'error');
  }finally{busy=false;syncControls();}
}

$('run-demo').addEventListener('click',liveProof);
