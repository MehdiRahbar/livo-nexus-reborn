'use strict';
/* LIVO R³ views: Missions, Verified result, Recall center, Trust center, Route map, Fragility map, Graph lab,
   Recovery arena, Agents & MCP. Loaded after studio.js and shares its globals (token, busy, pending, request, ...).
   Icons: Lucide (https://lucide.dev), ISC License. All DOM text is set with textContent; no remote assets. */
(()=>{
const SVGNS='http://www.w3.org/2000/svg';
const ICONS={
  'layout-dashboard':'<rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/>',
  'play':'<polygon points="6 3 20 12 6 21 6 3"/>',
  'inbox':'<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
  'shield-check':'<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
  'bell-ring':'<path d="M10.268 21a2 2 0 0 0 3.464 0"/><path d="M22 8c0-2.3-.8-4.3-2-6"/><path d="M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326"/><path d="M4 2C2.8 3.7 2 5.7 2 8"/>',
  'archive':'<rect width="20" height="5" x="2" y="3" rx="1"/><path d="M4 8v11a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8"/><path d="M10 12h4"/>',
  'lock-keyhole':'<circle cx="12" cy="16" r="1"/><rect x="3" y="10" width="18" height="12" rx="2"/><path d="M7 10V7a5 5 0 0 1 10 0v3"/>',
  'route':'<circle cx="6" cy="19" r="3"/><path d="M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15"/><circle cx="18" cy="5" r="3"/>',
  'activity':'<path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2"/>',
  'flask-conical':'<path d="M14 2v6a2 2 0 0 0 .245.96l5.51 10.08A2 2 0 0 1 18 22H6a2 2 0 0 1-1.755-2.96l5.51-10.08A2 2 0 0 0 10 8V2"/><path d="M6.453 15h11.094"/><path d="M8.5 2h7"/>',
  'gauge':'<path d="m12 14 4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/>',
  'bot':'<path d="M12 8V4H8"/><rect width="16" height="12" x="4" y="8" rx="2"/><path d="M2 14h2"/><path d="M20 14h2"/><path d="M15 13v2"/><path d="M9 13v2"/>',
  'zap':'<path d="M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z"/>',
  'file-text':'<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/>',
  'triangle-alert':'<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
  'sliders-horizontal':'<line x1="21" x2="14" y1="4" y2="4"/><line x1="10" x2="3" y1="4" y2="4"/><line x1="21" x2="12" y1="12" y2="12"/><line x1="8" x2="3" y1="12" y2="12"/><line x1="21" x2="16" y1="20" y2="20"/><line x1="12" x2="3" y1="20" y2="20"/><line x1="14" x2="14" y1="2" y2="6"/><line x1="8" x2="8" y1="10" y2="14"/><line x1="16" x2="16" y1="18" y2="22"/>',
  'package':'<path d="M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z"/><path d="M12 22V12"/><path d="m3.3 7 7.703 4.734a2 2 0 0 0 1.994 0L20.7 7"/><path d="m7.5 4.27 9 5.15"/>',
  'git-fork':'<circle cx="12" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><circle cx="18" cy="6" r="3"/><path d="M18 9v2c0 .6-.4 1-1 1H7c-.6 0-1-.4-1-1V9"/><path d="M12 12v3"/>',
  'chart-column':'<path d="M3 3v16a2 2 0 0 0 2 2h16"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>'
};
function paintIcons(){
  for(const host of document.querySelectorAll('[data-icon]')){
    if(host.firstChild)continue;
    const s=document.createElementNS(SVGNS,'svg');
    for(const [k,v] of Object.entries({viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':'2','stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true',focusable:'false'}))s.setAttribute(k,v);
    s.innerHTML=ICONS[host.dataset.icon]||'';
    host.append(s);
  }
}

const ART={rg_capture:'Project snapshot',rg_manifests:'Dependency manifests',rg_licenses:'License and notice files',rg_readmes:'README files',rg_texts:'Text files',rg_tests:'Test reports',rg_configs:'Config files',
  rg_deps:'Parsed dependencies',rg_f_deps:'Dependency findings',rg_f_license:'License findings',rg_f_readme:'README findings',rg_f_secrets:'Secret-scan findings',rg_f_tests:'Test findings',rg_f_config:'Config findings',
  rg_summary:'Readiness summary',rg_report_html:'Readiness report',csv:'CSV input',rows:'Validated rows',sales_stats:'Sales statistics',sales_html:'Sales report',text:'Text input',words:'Word tokens',text_stats:'Text statistics',text_html:'Text report',
  config:'Config input',config_entries:'Normalized config',config_findings:'Config findings',config_html:'Config audit report'};
const MISSION_NAME={guardian:'Release Guardian',csv:'Sales CSV summary',text:'Text metrics',config:'Config audit'};
const STATE_WORD={PASS:'verified',REUSED:'reused (re-verified)',INVALIDATED:'invalidated by a changed input',FAIL:'failed',BLOCKED:'blocked',REJECTED:'rejected by verifier'};
const artLabel=k=>ART[k]||k;
// Labels for manifest providers that are not installed in the graph yet (the catalog only lists installed ones).
const EXTRA_LABELS={rg_scan_secrets_lines:'Secret pattern scan (line engine)'};
const toolLabel=id=>{if(id==='input')return 'Project input';const m=toolMeta(id);return m.label&&m.label!==id?m.label:(EXTRA_LABELS[id]||id);};
let cfg=null,last=null,lastMs=null,labState=null,staged=[],revealed=false,recallCache=null;

function el(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined&&text!==null)e.textContent=String(text);return e;}
function add(parent,tag,cls,text){const e=el(tag,cls,text);parent.append(e);return e;}
function btn(parent,label,cls,fn){const b=add(parent,'button',cls||'secondary',label);b.type='button';b.addEventListener('click',fn);return b;}
async function api(path,data){return (await request(path,data)).json();}
function when(ms){try{return new Date(ms).toLocaleString();}catch(_){return '';}}
function relate(){return cfg&&cfg.mode==='RELATE';}
function guardianMission(){return (cfg?.missions||[]).find(m=>m.id==='guardian');}
function setBusy(b){busy=b;syncControls();}
function fail(host,e){host.replaceChildren();add(host,'p','fail',e.message||String(e));}

/* ---------------- page registry ---------------- */
Object.assign(pages,{missions:'Missions',result:'Verified result',recall:'Recall center',trust:'Trust center',routemap:'Route map',fragility:'Fragility map',graphlab:'Graph lab',arena:'Recovery arena',agents:'Agents & MCP',execute:'Data workflows'});
for(const p of ['routemap','fragility','graphlab','arena','agents','demo','execute'])proPages.add(p);

function syncR3(){
  const blocked=!token||busy||!!pending;
  const g=guardianMission();
  $('g-run').disabled=blocked||!g||!g.projects.length;
  $('g-project').disabled=busy||!!pending;
  for(const id of ['adv-publish','fr-run','arena-run'])$(id).disabled=blocked||!relate();
  $('gl-preview').disabled=blocked||!staged.length;$('gl-apply').disabled=blocked||!staged.length;$('gl-discard').disabled=busy||!staged.length;
  const ok=!!(last&&last.r.view.success&&last.r.report&&!(trustOf(last.r)?.status==='stale'));
  $('res-html').disabled=busy||!ok;$('res-pdf').disabled=busy||!ok||!pdfAvailable;$('res-again').disabled=blocked||!last;
  for(const b of document.querySelectorAll('[data-r3-action]'))b.disabled=blocked;
}
const baseSync=syncControls;
syncControls=function(){baseSync();syncR3();};

/* ---------------- missions ---------------- */
function renderMissions(){
  const g=guardianMission(),sel=$('g-project'),prev=sel.value;
  $('guardian-unavailable').hidden=!!g||!cfg;
  sel.replaceChildren(...(g?g.projects:[]).map(p=>new Option(p.label||p.alias,p.alias)));
  if(prev&&[...sel.options].some(o=>o.value===prev))sel.value=prev;
  const host=$('data-missions');host.replaceChildren();
  for(const m of (cfg?.missions||[]).filter(m=>m.id!=='guardian')){
    const a=add(host,'a','mission-card');a.href='#execute';
    add(a,'small','',m.tagline.toUpperCase());add(a,'strong','',m.title);add(a,'p','',m.description);
    a.addEventListener('click',()=>{$('kind').value=m.id;setKind();});
  }
}

async function runGuardian(alias,reuse){
  if(busy||pending||!token)return;
  const policy=document.querySelector('[name=g-policy]:checked').value;
  const req={kind:'guardian',input:alias,fail:[],controlled:false,policy};
  if(reuse)req.reuse='latest';
  const prog=$('g-progress'),err=$('g-error');err.hidden=true;
  prog.textContent='Checking '+(($('g-project').selectedOptions[0]||{}).textContent||alias)+' with trusted local providers…';prog.hidden=false;
  setBusy(true);status('Running Release Guardian…');
  const t0=performance.now();
  try{
    const r=await api('/api/guided/start',req);
    lastMs=Math.round(performance.now()-t0);
    renderResult(r);
  }catch(e){err.textContent=e.message;err.hidden=false;err.focus();status(e.message,'error');}
  finally{prog.hidden=true;setBusy(false);refreshInbox(false);refreshRecallCount();}
}
$('g-run').addEventListener('click',()=>runGuardian($('g-project').value,$('g-reuse').checked));

/* ---------------- verified result ---------------- */
function trustOf(r){return r.trust||r.view?.trust||null;}
function parseGuardian(html){
  const doc=new DOMParser().parseFromString(html,'text/html'),sum={};
  for(const tr of doc.querySelectorAll('table.summary tr'))sum[tr.querySelector('th')?.textContent||'']=tr.querySelector('td')?.textContent||'';
  const branches=[...doc.querySelectorAll('table.branches tr')].slice(1).map(tr=>{const c=[...tr.cells].map(x=>x.textContent);return {label:c[0],status:c[1],pass:+c[2],warn:+c[3],fail:+c[4],unknown:+c[5]};});
  const h=[...doc.querySelectorAll('h2')].find(x=>x.textContent==='Issues'),issues=[];
  for(const li of h?.nextElementSibling?.querySelectorAll('li')||[]){
    const b=li.querySelector('b');if(!b)continue;
    const st=b.textContent,rest=li.textContent.slice(st.length).trim(),cut=rest.indexOf(' — ');
    const head=cut<0?rest:rest.slice(0,cut),msg=cut<0?'':rest.slice(cut+3),parts=head.split(' · ');
    issues.push({status:st,branch:parts[0],check:parts[1]||'',where:parts.slice(2).join(' · '),message:msg});
  }
  return {sum,branches,issues};
}
const ORDER={FAIL:0,UNKNOWN:1,WARN:2,PASS:3};
function verdictClass(v){return v==='NOT READY'?'verdict-fail':v==='READY'?'verdict-pass':'verdict-warn';}

function story(v){
  const r3=v.r3||{},out=[];
  if(r3.repairs)out.push(['Repaired an earlier result that was under recall review.','The earlier result stays in history as it was; this run supersedes it.']);
  if(r3.reused_from&&r3.reused.length)out.push([`Reused ${r3.reused.length} verified artifact${r3.reused.length===1?'':'s'} from the previous run.`,'Re-verified before use: '+r3.reused.map(artLabel).join(', ')]);
  else if(r3.reused_from)out.push(['Looked for reusable work from the previous run; everything relevant had changed.','']);
  if(r3.seed_dropped?.length)out.push([`Did not reuse ${r3.seed_dropped.length} earlier artifact${r3.seed_dropped.length===1?'':'s'}.`,r3.seed_dropped.map(([k,why])=>artLabel(k)+': '+why).join('; ')]);
  const ran=r3.recomputed||[];
  out.push([ran.length?`Ran ${ran.length} provider${ran.length===1?'':'s'} for what changed or was missing.`:'Nothing needed to run again.',ran.map(toolLabel).join(', ')]);
  if(v.blocked.length){
    const alt=ran.filter(t=>!v.blocked.includes(t)&&['rg_deps_strict','rg_summarize','rg_render','rg_scan_secrets_lines','csv_sqlite_summary','csv_render','text_summary','text_render','config_policy_eval','config_render'].includes(t));
    out.push([`Rerouted around ${v.blocked.map(toolLabel).join(', ')}.`,alt.length?'Took another trusted route through the graph: '+alt.map(toolLabel).join(' → '):'Planned a different trusted route through the graph.']);
  }
  if(r3.ignored?.length)out.push([`Ignored ${r3.ignored.length} provider${r3.ignored.length===1?'':'s'} in the graph.`,r3.ignored.map(([id,why])=>toolLabel(id)+': '+why).join('; ')]);
  if(v.success)out.push(['An independent verifier re-checked every artifact before the report was released.','Receipts are recorded in the Relate provenance graph.']);
  return out;
}

function renderMissionResult(){
  if(!last){$('result-empty').hidden=false;$('result-body').hidden=true;return;}
  const r=last.r,v=r.view,r3=v.r3||{},t=trustOf(r),isG=r3.mission==='guardian';
  $('result-empty').hidden=true;$('result-body').hidden=false;
  const box=$('verdict');box.className='verdict';
  $('verdict-mission').textContent=(MISSION_NAME[r3.mission]||v.goal).toUpperCase()+(r3.project?' · '+(((guardianMission()?.projects||[]).find(p=>p.alias===r3.project)||{}).label||r3.project):'');
  const alert=$('result-alert');alert.hidden=true;
  let g=null;
  if(v.success&&r.report&&isG){
    g=parseGuardian(r.report);
    $('verdict-title').textContent=g.sum['Verdict']||'Verified';
    $('verdict-sub').textContent=`${g.sum['Files analysed']} files analysed · ${g.sum['Files skipped']} skipped · ${g.sum['Issues']} issue${g.sum['Issues']==='1'?'':'s'} found`;
    box.classList.add(verdictClass(g.sum['Verdict']));
  }else if(v.success){
    $('verdict-title').textContent='Verified report';$('verdict-sub').textContent='Produced by trusted providers and re-checked by the independent verifier.';box.classList.add('verdict-pass');
  }else{
    $('verdict-title').textContent='Stopped without a report';$('verdict-sub').textContent=v.error||'No verified route was available.';box.classList.add('verdict-fail');
  }
  const badge=$('trust-badge');
  if(t){badge.hidden=false;badge.textContent=t.label;badge.className='status-badge '+(t.status==='trusted'?'badge-verified':t.status==='stale'?'badge-stale':'badge-legacy');}else badge.hidden=true;
  $('verdict-run').textContent=r3.origin==='agent'?'Submitted by an agent':'';
  if(t&&t.status==='stale'){alert.textContent='Under recall review: '+t.explanation+' Downloads are blocked until the result is repaired.';alert.hidden=false;}
  $('m-calls').textContent=v.calls.length+(v.blocked.length?` (${v.blocked.length} failed)`:'');
  $('m-reused').textContent=(r3.reused||[]).length;
  $('m-rerouted').textContent=v.blocked.length?v.blocked.map(toolLabel).join(', '):'None';
  $('m-time').textContent=last.ms!=null?(last.ms/1000).toFixed(1)+' s':'—';
  const st=$('r3-story');st.replaceChildren();
  for(const [a,b] of story(v)){const li=add(st,'li','',a);if(b)add(li,'small','',b);}
  $('res-again').textContent=isG?'Check again (reuse verified work)':'New data mission';
  const grid=$('branch-grid');grid.replaceChildren();grid.hidden=!g;
  $('issues-panel').hidden=!g;$('generic-summary').hidden=!!g||!v.success;
  if(g){
    for(const b of g.branches){
      const c=add(grid,'article','branch branch-'+b.status);add(c,'span','chip chip-'+b.status,b.status);add(c,'h3','',b.label);
      add(c,'p','',[b.fail&&b.fail+' fail',b.warn&&b.warn+' warning'+(b.warn>1?'s':''),b.unknown&&b.unknown+' unknown',b.pass+' passed'].filter(Boolean).join(' · '));
    }
    const list=$('issue-list');list.replaceChildren();
    const issues=g.issues.slice().sort((a,b)=>ORDER[a.status]-ORDER[b.status]);
    $('issue-count').textContent=issues.length?issues.length+' to review':'';
    if(!issues.length)add(list,'li','','No issues found by these checks.');
    for(const i of issues){const li=add(list,'li');add(li,'span','chip chip-'+i.status,i.status);const d=add(li,'div');add(d,'strong','',i.branch+(i.check?' · '+i.check.replaceAll('-',' '):''));add(d,'p','',i.message);if(i.where)add(d,'small','',i.where);}
    $('result-limits').textContent='Bounded, offline heuristics over a read-only snapshot of the project (at most 200 files, 128 KiB per file, 2 MiB in total). Not a legal, security or vulnerability audit. Tests were not executed; test evidence comes from existing reports.';
  }else{
    const cards=$('generic-cards');cards.replaceChildren();
    if(v.success&&r.report){const doc=new DOMParser().parseFromString(r.report,'text/html');for(const row of doc.querySelectorAll('tr')){if(!row.querySelector('th'))continue;const c=add(cards,'article');add(c,'small','',row.querySelector('th').textContent);add(c,'strong','',row.querySelector('td')?.textContent||'');}}
    $('result-limits').textContent='';
  }
  syncR3();
}
const baseRender=renderResult;
renderResult=function(r){
  baseRender(r);
  if(r.status==='awaiting_approval')return;
  last={r,ms:lastMs};lastMs=null;
  renderMissionResult();
  location.hash='result';
  setTimeout(()=>$('verdict-title').focus({preventScroll:true}),60);
};
$('res-html').addEventListener('click',()=>{if(last?.r.report)download(new Blob([last.r.report],{type:'text/html'}),'livo-verified-report.html');});
$('res-pdf').addEventListener('click',async()=>{try{const res=await request('/api/pdf',{run_id:last.r.view.run_id});download(await res.blob(),'livo-verified-report.pdf');}catch(e){status(e.message,'error');}});
$('res-again').addEventListener('click',()=>{const v=last?.r.view;if(!v)return;if(v.r3?.mission==='guardian'){$('g-project').value=v.r3.project;runGuardian(v.r3.project,true);}else location.hash='execute';});

/* ---------------- route map ---------------- */
async function loadRoute(){
  const rid=last?.r.view.run_id||current?.run_id;
  const canvas=$('rm-canvas');
  if(!rid||!token){canvas.replaceChildren(el('p','empty','Run a mission, then open its route map.'));return;}
  try{
    const d=await api('/api/route',{run_id:rid}),v=d.view;
    $('rm-title').textContent=(MISSION_NAME[v.r3?.mission]||v.goal)+(v.r3?.project?' · '+v.r3.project:'')+' · '+(v.success?'verified':'stopped');
    let nodes,edges;
    if(d.lineage&&d.lineage.receipts.length){
      const byId=new Map(d.lineage.receipts.map(x=>[x.id,x]));
      nodes=d.lineage.receipts.map(x=>({kind:x.kind,producer:x.producer,version:x.version,mode:x.mode}));
      edges=d.lineage.edges.map(e=>[byId.get(e.src).kind,byId.get(e.dst).kind]);
    }else{
      const ran=new Set(v.calls);
      nodes=v.artifacts.map(a=>({kind:a.kind,producer:a.producer||'input',version:'',mode:!a.producer||a.producer==='input'?'input':ran.has(a.producer)?'computed':'reused'}));
      edges=v.artifacts.flatMap(a=>a.depends_on.map(x=>[a.kind,x.kind]));
    }
    drawRoute(nodes,edges);
    const tb=$('rm-table');tb.replaceChildren();
    const deps=new Map();for(const [a,b] of edges){if(!deps.has(a))deps.set(a,[]);deps.get(a).push(b);}
    for(const n of nodes.slice().sort((a,b)=>a.mode.localeCompare(b.mode)||a.kind.localeCompare(b.kind))){
      const tr=add(tb,'tr');add(tr,'td','',artLabel(n.kind));add(tr,'td','',toolLabel(n.producer));add(tr,'td','',n.version==='input'?'—':n.version||'—');
      add(tr,'td','',n.mode==='computed'?'Computed in this run':n.mode==='reused'?'Reused, re-verified':'Project input');
      add(tr,'td','',(deps.get(n.kind)||[]).map(artLabel).join(', ')||'—');
    }
    const ol=$('rm-trace');ol.replaceChildren();
    for(const [tool,s] of v.trace)add(ol,'li',s==='PASS'?'pass':s==='REUSED'?'':'fail',toolLabel(tool)+' — '+(STATE_WORD[s]||s.toLowerCase()));
    if(!v.trace.length)add(ol,'li','','No provider attempts recorded.');
  }catch(e){fail(canvas,e);}
}
function drawRoute(nodes,edges){
  const host=$('rm-canvas');host.replaceChildren();
  if(!nodes.length){add(host,'p','empty','No recorded artifacts.');return;}
  const deps=new Map(nodes.map(n=>[n.kind,[]]));for(const [a,b] of edges)if(deps.has(a)&&deps.has(b))deps.get(a).push(b);
  const depth=new Map();const dz=(k,seen=new Set())=>{if(depth.has(k))return depth.get(k);if(seen.has(k))return 0;seen.add(k);const d=Math.max(-1,...deps.get(k).map(x=>dz(x,seen)))+1;depth.set(k,d);return d;};
  for(const n of nodes)dz(n.kind);
  const W=178,H=46,GX=46,GY=14,cols=new Map(),pos=new Map();
  for(const n of nodes.slice().sort((a,b)=>a.kind.localeCompare(b.kind))){const d=depth.get(n.kind),i=cols.get(d)||0;pos.set(n.kind,[12+d*(W+GX),12+i*(H+GY)]);cols.set(d,i+1);}
  const w=Math.max(...[...pos.values()].map(p=>p[0]))+W+12,h=Math.max(...[...pos.values()].map(p=>p[1]))+H+12;
  const svg=document.createElementNS(SVGNS,'svg');
  const set=(e,a)=>{for(const [k,v] of Object.entries(a))e.setAttribute(k,String(v));return e;};
  set(svg,{viewBox:`0 0 ${w} ${h}`,width:w,height:h,role:'img','aria-label':`Route map: ${nodes.filter(n=>n.mode==='computed').length} computed, ${nodes.filter(n=>n.mode==='reused').length} reused, ${nodes.filter(n=>n.mode==='input').length} input artifacts. The route table below lists every artifact.`});
  const defs=set(document.createElementNS(SVGNS,'defs'),{}),mk=set(document.createElementNS(SVGNS,'marker'),{id:'rmarrow',markerWidth:7,markerHeight:7,refX:6,refY:3,orient:'auto'});
  mk.append(set(document.createElementNS(SVGNS,'path'),{d:'M0 0L6 3L0 6Z',fill:'#929daf'}));defs.append(mk);svg.append(defs);
  for(const [a,b] of edges){const p=pos.get(b),q=pos.get(a);if(!p||!q)continue;const mx=(p[0]+W+q[0])/2;svg.append(set(document.createElementNS(SVGNS,'path'),{d:`M${p[0]+W} ${p[1]+H/2} C${mx} ${p[1]+H/2} ${mx} ${q[1]+H/2} ${q[0]} ${q[1]+H/2}`,class:'graph-edge','marker-end':'url(#rmarrow)'}));}
  for(const n of nodes){
    const [x,y]=pos.get(n.kind),g=set(document.createElementNS(SVGNS,'g'),{class:'rm-node rm-'+n.mode});
    const tt=document.createElementNS(SVGNS,'title');tt.textContent=`${artLabel(n.kind)} · ${toolLabel(n.producer)} · ${n.mode}`;g.append(tt);
    g.append(set(document.createElementNS(SVGNS,'rect'),{x,y,width:W,height:H,rx:8}));
    const t1=set(document.createElementNS(SVGNS,'text'),{x:x+10,y:y+19});const lab=artLabel(n.kind);t1.textContent=lab.length>25?lab.slice(0,24)+'…':lab;g.append(t1);
    const t2=set(document.createElementNS(SVGNS,'text'),{x:x+10,y:y+35,class:'sub'});const sub=(n.mode==='input'?'input':n.mode==='reused'?'reused · ':'computed · ')+(n.mode==='input'?'':toolLabel(n.producer));t2.textContent=sub.length>30?sub.slice(0,29)+'…':sub;g.append(t2);
    svg.append(g);
  }
  host.append(svg);
}

/* ---------------- recall center ---------------- */
async function refreshRecallCount(){
  if(!relate()||!token)return;
  try{recallCache=await api('/api/recall/state',{});const n=recallCache.advisories.reduce((s,a)=>s+a.affected_runs.filter(r=>!r.repaired_by.length).length,0);const c=$('recall-count');c.textContent=n;c.hidden=!n;}catch(_){}
}
async function loadRecall(){
  const list=$('adv-list');
  if(!relate()){list.replaceChildren(el('p','muted','Recall needs the native Relate workspace.'));return;}
  try{
    const d=await api('/api/recall/state',{});recallCache=d;
    $('rc-total').textContent=d.verified_runs;$('rc-affected').textContent=d.affected_run_count;$('rc-ok').textContent=d.unaffected_run_count;$('rc-adv').textContent=d.advisories.length;
    const sel=$('adv-tool'),prev=sel.value;sel.replaceChildren();
    for(const p of d.provider_versions.filter(p=>p.receipts>0))sel.append(new Option(`${toolLabel(p.tool)} ${p.version} · used by ${p.receipts} receipt${p.receipts===1?'':'s'}`,p.tool+'@'+p.version));
    if(prev&&[...sel.options].some(o=>o.value===prev))sel.value=prev;
    if(!sel.options.length)sel.append(new Option('Run a mission first',''));
    list.replaceChildren();
    if(!d.advisories.length)add(list,'p','muted','No active advisories. Every verified result is currently trusted.');
    for(const a of d.advisories){
      const box=add(list,'article','advisory');
      add(box,'strong','',`${toolLabel(a.tool)} ${a.version}`);add(box,'p','',a.reason);
      add(box,'small','muted',`Published ${when(a.created)} · ${a.affected_runs.length} result${a.affected_runs.length===1?'':'s'} depend on it (${a.affected_receipts} receipts)`);
      const ul=add(box,'ul','affected');
      for(const r of a.affected_runs){
        const li=add(ul,'li');add(li,'span','',`${MISSION_NAME[r.mission]||r.mission}${r.alias?' · '+r.alias:''} · ${when(r.finished)}`);
        if(r.repaired_by.length)add(li,'span','status-badge badge-verified','Repaired by a newer run');
        else{const b=btn(li,'Repair (reuse the rest)','secondary small-btn',()=>repairRun(r.id));b.dataset.r3Action='1';}
      }
      const acts=add(box,'div','actions');const w=btn(acts,'Withdraw advisory','quiet small-btn',()=>withdraw(a.id));w.dataset.r3Action='1';
    }
    syncR3();refreshRecallCount();
  }catch(e){fail(list,e);}
}
async function repairRun(rid){
  if(busy)return;setBusy(true);status('Repairing a result under recall review…');const t0=performance.now();
  try{const r=await api('/api/recall/repair',{run_id:rid});lastMs=Math.round(performance.now()-t0);setBusy(false);renderResult(r);}
  catch(e){status(e.message,'error');$('adv-note').textContent=e.message;}
  finally{setBusy(false);refreshRecallCount();}
}
async function withdraw(id){
  if(busy)return;setBusy(true);
  try{await api('/api/recall/withdraw',{advisory_id:id});$('adv-note').textContent='Advisory withdrawn. Affected results are trusted again unless another advisory applies.';}
  catch(e){$('adv-note').textContent=e.message;}finally{setBusy(false);loadRecall();}
}
$('adv-publish').addEventListener('click',async()=>{
  const v=$('adv-tool').value;if(!v||busy)return;const at=v.lastIndexOf('@');
  setBusy(true);
  try{const r=await api('/api/recall/advisory',{tool:v.slice(0,at),version:v.slice(at+1),reason:$('adv-reason').value});
    $('adv-note').textContent=r.duplicate?'An active advisory already exists for this provider version.':`Advisory published. ${r.affected_runs.length} verified result${r.affected_runs.length===1?' is':'s are'} now under recall review; new runs avoid this provider version.`;}
  catch(e){$('adv-note').textContent=e.message;}finally{setBusy(false);loadRecall();}
});

/* ---------------- trust center ---------------- */
async function loadTrust(){
  const m=$('tc-metrics');
  try{
    const d=await api('/api/trust/inventory',{});
    m.replaceChildren();
    const g=d.graph||{};
    for(const [k,v] of [['Run folders',d.workspace.run_folders],['Verified reports',d.workspace.reports],['Runs with stored input',g.artifacts_with_data!==undefined?g.checkpoint_runs:'—'],['Forgotten / deleted',g.run_records!==undefined?`${g.forgotten_runs} / ${g.deleted_runs}`:'—']]){const a=add(m,'article');add(a,'small','',k);add(a,'strong','',v);}
    const tb=$('tc-storage');tb.replaceChildren();
    for(const s of d.storage){const tr=add(tb,'tr');add(tr,'td','',s.item);add(tr,'td','',s.where);add(tr,'td','',s.why);add(tr,'td','',s.contains_input===true?'Yes':s.contains_input==='derived'?'Derived output':'No');}
    const lim=$('tc-limits');lim.replaceChildren();for(const l of d.limits)add(lim,'li','',l);
    const h=await api('/api/history',{}),host=$('tc-runs');host.replaceChildren();
    if(!h.runs.length)add(host,'p','muted','No runs stored.');
    for(const v of h.runs.slice(0,40)){
      const row=add(host,'article','history-row'),main=add(row,'div','history-main');
      add(main,'strong','',`${v.workflow_id?MISSION_NAME[v.workflow_id]||v.workflow_id:v.goal} · ${v.success?'verified':'stopped'}${v.trust_label?' · '+v.trust_label:''}`);
      add(main,'small','muted',v.run_id);
      const acts=add(row,'div','tc-actions');
      const f=btn(acts,'Forget input','secondary small-btn',()=>forget(v.run_id));f.dataset.r3Action='1';
      const del=btn(acts,'Delete run','secondary small-btn',()=>removeRun(v.run_id));del.dataset.r3Action='1';
    }
    syncR3();
  }catch(e){fail(m,e);}
}
async function forget(rid){
  if(busy||!confirm('Forget this run\'s input? Its digests and verified report stay, but it can no longer be reused or re-verified.'))return;
  setBusy(true);try{const r=await api('/api/trust/forget',{run_id:rid});status(`Input forgotten (${r.artifacts_cleared} stored artifacts cleared).`,'success');}catch(e){status(e.message,'error');}finally{setBusy(false);loadTrust();}
}
async function removeRun(rid){
  if(busy||!confirm('Delete this run\'s evidence, checkpoint and approval row? This cannot be undone.'))return;
  setBusy(true);try{const r=await api('/api/trust/delete',{run_id:rid});status('Run deleted: '+r.removed.join(', '),'success');if(last?.r.view.run_id===rid){last=null;renderMissionResult();}}catch(e){status(e.message,'error');}finally{setBusy(false);loadTrust();}
}

/* ---------------- fragility map ---------------- */
async function loadFragility(){
  const m=$('fr-metrics');
  if(!relate()){m.replaceChildren(el('p','muted','The Fragility map needs the native Relate workspace.'));return;}
  try{
    const d=await api('/api/fragility',{mission:$('fr-mission').value,policy:$('fr-policy').value});
    m.replaceChildren();
    const crit=d.providers.filter(p=>p.classification==='critical'),cov=d.providers.filter(p=>p.classification==='covered');
    for(const [k,v] of [['Goal reachable',d.reachable?'Yes':'No'],['Main route cost',d.primary_cost??'—'],['Single points of failure',crit.length],['Covered by an alternative',cov.length]]){const a=add(m,'article');add(a,'small','',k);add(a,'strong',k==='Single points of failure'&&crit.length?'fail':'',v);}
    const tb=$('fr-table');tb.replaceChildren();
    const rank={critical:0,uncertain:1,covered:2};
    for(const p of d.providers.slice().sort((a,b)=>rank[a.classification]-rank[b.classification]||a.id.localeCompare(b.id))){
      const tr=add(tb,'tr'),td=add(tr,'td');add(td,'strong','',toolLabel(p.id));add(td,'code','route-id',p.id);
      add(tr,'td','',p.on_primary_route?'Yes':'No');
      const c=add(tr,'td');add(c,'span','chip '+(p.classification==='critical'?'chip-FAIL':p.classification==='covered'?'chip-PASS':'chip-UNKNOWN'),p.classification==='critical'?'Mission breaks':p.classification==='covered'?'Reroutes':'Uncertain');
      const w=add(tr,'td');add(w,'span','',p.reason);if(p.classification==='covered'&&p.fallback_route.length)add(w,'small','muted',' Fallback: '+p.fallback_route.filter(x=>!d.primary_route.includes(x)).map(toolLabel).join(' → ')+` (cost ${p.fallback_cost})`);
    }
    if(d.ignored?.length){const tr=add(tb,'tr');const td=add(tr,'td');td.colSpan=4;td.textContent='Ignored by planning: '+d.ignored.map(([id,why])=>toolLabel(id)+' ('+why+')').join('; ');}
    const cb=$('fr-caps');cb.replaceChildren();
    for(const c of d.capabilities){const tr=add(cb,'tr');add(tr,'td','',artLabel(c.id));add(tr,'td','',c.providers.map(toolLabel).join(', '));add(tr,'td',c.unavoidable?'fail':'',c.unavoidable?(c.single_provider?'Yes, single provider':'Yes'):'No');}
  }catch(e){fail(m,e);}
}
$('fr-run').addEventListener('click',loadFragility);

/* ---------------- graph lab ---------------- */
function stagedFor(tool,op){return staged.find(c=>c.tool===tool&&c.op===op);}
function stage(change){staged=staged.filter(c=>!(c.tool===change.tool&&(c.op===change.op||(['enable','disable'].includes(c.op)&&['enable','disable'].includes(change.op)))));if(change.keep!==false)staged.push({op:change.op,tool:change.tool,...(change.value!==undefined?{value:change.value}:{})});$('gl-note').textContent=staged.length?`${staged.length} change${staged.length===1?'':'s'} staged.`:'';syncR3();}
async function loadLab(){
  if(!relate()){$('gl-table').replaceChildren();$('gl-note').textContent='Graph lab needs the native Relate workspace.';return;}
  try{labState=await api('/api/lab/state',{});renderLab();}catch(e){$('gl-note').textContent=e.message;}
}
function renderLab(){
  const tb=$('gl-table');tb.replaceChildren();const mission=$('gl-mission').value;
  for(const p of labState.providers.filter(p=>p.mission===mission)){
    const tr=add(tb,'tr'),td=add(tr,'td');add(td,'strong','',toolLabel(p.id));add(td,'code','route-id',p.id);
    add(tr,'td','',p.graph_version||p.manifest_version);
    const ct=add(tr,'td');
    if(p.in_graph){const i=document.createElement('input');i.type='number';i.min='1';i.max='100';i.value=String(stagedFor(p.id,'cost')?.value??p.cost);i.setAttribute('aria-label','Planning cost of '+toolLabel(p.id));
      i.addEventListener('change',()=>{const n=Number(i.value);if(Number.isInteger(n)&&n>=1&&n<=100){stage({op:'cost',tool:p.id,value:n,keep:n!==p.cost});tr.classList.toggle('staged',!!staged.find(c=>c.tool===p.id));}});ct.append(i);}
    else ct.textContent=String(p.cost);
    const et=add(tr,'td');
    if(p.in_graph){const c=document.createElement('input');c.type='checkbox';const s=staged.find(x=>x.tool===p.id&&(x.op==='enable'||x.op==='disable'));c.checked=s?s.op==='enable':p.enabled;c.setAttribute('aria-label','Enable '+toolLabel(p.id));
      c.addEventListener('change',()=>{stage({op:c.checked?'enable':'disable',tool:p.id,keep:c.checked!==p.enabled});tr.classList.toggle('staged',!!staged.find(x=>x.tool===p.id));});et.append(c);}
    else et.textContent='—';
    const s=add(tr,'td');
    if(p.installable){const on=!!stagedFor(p.id,'install');const b=btn(s,on?'Install staged':'Install from manifest','secondary small-btn',()=>{stage({op:'install',tool:p.id,keep:!stagedFor(p.id,'install')});renderLab();});b.setAttribute('aria-pressed',String(on));}
    else add(s,'span',p.advised?'chip chip-FAIL':'chip chip-PASS',p.advised?'Advisory':'In graph');
    if(staged.find(x=>x.tool===p.id))tr.classList.add('staged');
  }
  const ev=$('gl-events');ev.replaceChildren();
  if(!labState.events.length)add(ev,'li','','No graph changes recorded yet.');
  for(const e of labState.events)add(ev,'li','',`${when(e.at)} · ${toolLabel(e.tool)} · ${e.field}: ${e.before} → ${e.after} · ${e.actor}`);
  syncR3();
}
function renderDiff(missions){
  const host=$('gl-diff');host.replaceChildren();
  for(const [m,d] of Object.entries(missions)){
    add(host,'h3','',MISSION_NAME[m]||m);const g=add(host,'div','diff');
    for(const [name,x] of [['Before',d.before],['After',d.after]]){const a=add(g,'article');add(a,'h3','',name);add(a,'p','',x.reachable?`Main route (cost ${x.cost}): `+x.route.map(toolLabel).join(' → '):'No verified route: the mission would stop.');add(a,'p',x.critical.length?'fail':'pass',x.critical.length?'Single points of failure: '+x.critical.map(toolLabel).join(', '):'No single point of failure');}
  }
}
$('gl-mission').addEventListener('change',()=>labState&&renderLab());
$('gl-preview').addEventListener('click',async()=>{if(busy)return;setBusy(true);try{const r=await api('/api/lab/preview',{changes:staged});renderDiff(r.missions);$('gl-note').textContent='Preview only. Nothing has changed yet.';}catch(e){$('gl-note').textContent=e.message;}finally{setBusy(false);}});
$('gl-apply').addEventListener('click',async()=>{if(busy)return;setBusy(true);try{const r=await api('/api/lab/apply',{changes:staged});renderDiff(r.preview);staged=[];labState=r.state;renderLab();$('gl-note').textContent=`Applied ${r.applied.length} change${r.applied.length===1?'':'s'} to the Relate graph. New runs use the changed graph.`;}catch(e){$('gl-note').textContent=e.message;}finally{setBusy(false);}});
$('gl-discard').addEventListener('click',()=>{staged=[];$('gl-note').textContent='Staged changes discarded.';renderLab();});

/* ---------------- recovery arena ---------------- */
const STRAT={full_restart:'Full restart',fixed_fallback:'Fixed fallback',livo:'LIVO'};
function renderArena(d){
  const host=$('arena-out');host.replaceChildren();
  if(!d.available){add(host,'p','muted','No arena result in this workspace yet. Run it to measure the three strategies.');return;}
  const head=add(host,'p','muted',`Measured ${when(Date.parse(d.generated_at))} in ${d.duration_s} s on ${d.project}. ${d.all_outputs_match?'Every successful strategy produced a byte-identical report.':'Warning: outputs differed between strategies.'}`);
  head.classList.toggle('fail',!d.all_outputs_match);
  for(const s of d.scenarios){
    const p=add(host,'div','panel arena-scn');add(p,'h2','',s.title);add(p,'p','muted',s.question+' '+s.finding);
    const max=Math.max(1,...s.results.map(r=>r.calls));
    for(const r of s.results){
      const row=add(p,'div','arena-row');add(row,'strong','',STRAT[r.strategy]);
      const bar=add(row,'div','bar'+(r.strategy==='livo'?' bar-livo':'')+(r.success?'':' bar-failed'));bar.setAttribute('role','img');bar.setAttribute('aria-label',`${STRAT[r.strategy]}: ${r.calls} provider calls${r.success?'':', did not finish'}`);
      const fill=add(bar,'span');fill.style.width=Math.max(2,Math.round(100*r.calls/max))+'%';
      add(row,'small','',`${r.calls} calls · ${r.units} units${r.repeated_work!=null?' · '+r.repeated_work+' repeated':''}${r.success?'':' · did not finish'}`);
      if(r.note||r.basis!=='measured'){const n=add(p,'p','arena-note',[r.note,r.basis!=='measured'?r.basis:''].filter(Boolean).join(' · '));n.prepend(STRAT[r.strategy]+': ');}
    }
  }
  const t=add(host,'div','panel');add(t,'h2','','Totals across scenarios');
  for(const [k,v] of Object.entries(d.totals))add(t,'p','',`${STRAT[k]}: ${v.calls} provider calls, ${v.units} cost units, ${v.failed_scenarios} scenario${v.failed_scenarios===1?'':'s'} not finished`);
  add(t,'p','muted','Times are local wall-clock measurements on this machine. Aborted full-restart attempts are counted up to the failed call. Recall rows for full restart and fixed fallback assume every verified result must be redone because they keep no lineage.');
}
async function loadArena(){try{renderArena(await api('/api/arena/last',{}));}catch(e){fail($('arena-out'),e);}}
$('arena-run').addEventListener('click',async()=>{
  if(busy)return;const p=$('arena-progress');p.textContent='Running real missions in a private temporary workspace. This takes about a minute; other actions wait until it finishes.';p.hidden=false;setBusy(true);status('Recovery arena running…');
  try{renderArena(Object.assign(await api('/api/arena/run',{}),{available:true}));status('Recovery arena finished','success');}catch(e){fail($('arena-out'),e);status(e.message,'error');}
  finally{p.hidden=true;setBusy(false);}
});

/* ---------------- agents & MCP ---------------- */
function renderMcp(){
  if(!cfg)return;
  const tok=revealed?cfg.agent_token:'<hidden: use Show agent token>';
  const conf={mcpServers:{'livo-nexus':{command:'python',args:['-m','nexus.mcp_stdio','--studio-url',cfg.origin],env:{NEXUS_MCP_TOKEN:tok}}}};
  $('mcp-config').textContent=JSON.stringify(conf,null,2)+'\n\n# Run from the LIVO folder with its virtual environment\'s python.';
  $('mcp-reveal').textContent=revealed?'Hide agent token':'Show agent token';$('mcp-reveal').setAttribute('aria-pressed',String(revealed));
}
$('mcp-reveal').addEventListener('click',()=>{revealed=!revealed;renderMcp();});
$('mcp-copy').addEventListener('click',async()=>{
  const was=revealed;revealed=true;renderMcp();const text=$('mcp-config').textContent;revealed=was;renderMcp();
  try{await navigator.clipboard.writeText(text);$('mcp-note').textContent='Configuration copied, including the agent token.';}catch(_){$('mcp-note').textContent='Copy is not available in this browser. Show the token and copy the text manually.';}
});

/* ---------------- routing & boot ---------------- */
function onPage(){
  const page=location.hash.slice(1);
  if(!token)return;
  if(page==='result')renderMissionResult();
  else if(page==='routemap')loadRoute();
  else if(page==='recall')loadRecall();
  else if(page==='trust')loadTrust();
  else if(page==='fragility')loadFragility();
  else if(page==='graphlab')loadLab();
  else if(page==='arena')loadArena();
  else if(page==='agents')renderMcp();
}
window.addEventListener('hashchange',onPage);
paintIcons();
route();
syncR3();
fetch('/api/config').then(r=>{if(!r.ok)throw new Error('Connection failed');return r.json();}).then(c=>{
  cfg=c;renderMissions();renderMcp();
  const wait=()=>{if(token){syncControls();onPage();refreshRecallCount();}else setTimeout(wait,50);};wait();
}).catch(()=>{});
})();
