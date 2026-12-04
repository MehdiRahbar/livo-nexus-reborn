"""Bounded auto / approval-driven pure-tool execution. Pending approval boundaries are persisted; interrupted claims are never replayed.
No approval grants filesystem, network, arbitrary execution, or external side effects.

R³ additions (native Relate only): Release Guardian missions over server-configured project aliases,
Reuse (seed a new run from a previous run's verified artifacts; DurableEngine re-validates everything),
advisory-aware routing (providers whose current version has an active advisory are excluded) and
append-only provenance recording at the end of every run.
"""
from dataclasses import dataclass
from hashlib import sha256
import json,secrets,time,uuid,re
from dataclasses import asdict
from .approval_store import ApprovalStore
from .contracts import FixtureRegistry
from .checkpoint import FixtureFileStore
from .graph_scope import GoalRegistry
from .independent_tools import TOOLS
from .file_tools import MAX_INPUT
from .input_validation import validate_studio_input
from .file_workflow import KINDS
from .phase6 import engine,REVISION
from .recent_history import RecentHistory,Policy
from .planner import NoPlan,SearchLimit
from .runtime import ToolFailure
from .run_view import build,save_new
from .trusted_catalog import trust
from .manifest import VERSIONS

MISSIONS=tuple(KINDS)+('guardian',)
GUARDIAN_GOAL='rg_report_html'
OPTIONAL_KEYS={'reuse','origin','repairs'}

@dataclass(frozen=True)
class ExecutionPolicy:
    mode:str='auto'
    adaptive:bool=True
    max_calls:int=12
    max_units:int=24
    excluded:tuple=()
    def __post_init__(self):
        if self.mode not in ('auto','review') or type(self.adaptive) is not bool:raise ValueError('invalid execution mode')
        if type(self.max_calls) is not int or not 1<=self.max_calls<=20 or type(self.max_units) is not int or not 1<=self.max_units<=100:raise ValueError('invalid execution budget')
        if not isinstance(self.excluded,tuple) or any(not isinstance(x,str) for x in self.excluded) or len(set(self.excluded))!=len(self.excluded) or not set(self.excluded)<={t.id for t in TOOLS}:raise ValueError('invalid provider exclusions')
    @classmethod
    def parse(cls,p):
        if p=='balanced':return cls()
        if p=='guided':return cls(mode='review')
        if p=='economy':return cls(adaptive=False,max_calls=6,max_units=8)
        if not isinstance(p,dict) or set(p)!={'mode','adaptive','max_calls','max_units','excluded'} or not isinstance(p['excluded'],list):raise ValueError('invalid policy')
        return cls(**(p|{'excluded':tuple(p['excluded'])}))

def policy_budget(kind,policy):
    """Guardian runs have more steps; presets scale to the mission (still bounded, same semantics)."""
    if kind!='guardian' or not isinstance(policy,str):return ExecutionPolicy.parse(policy)
    if policy=='balanced':return ExecutionPolicy(max_calls=20,max_units=40)
    if policy=='guided':return ExecutionPolicy(mode='review',max_calls=20,max_units=40)
    if policy=='economy':return ExecutionPolicy(adaptive=False,max_calls=12,max_units=16)
    return ExecutionPolicy.parse(policy)

class AwaitApproval(Exception):pass
class BudgetStop(ToolFailure):pass

class Session:
    def __init__(self,studio,req,clock,restore=None,*,learn=True):
        base={'kind','input','fail','controlled','policy'}
        if not isinstance(req,dict) or not base<=set(req) or not set(req)<=base|OPTIONAL_KEYS:raise ValueError('invalid guided request')
        kind=req['kind'];raw=req['input'];fail=req['fail'];controlled=req['controlled']
        if not isinstance(kind,str) or kind not in MISSIONS or not isinstance(raw,str) or not isinstance(fail,list) or any(not isinstance(x,str) for x in fail) or len(fail)>len(TOOLS) or len(set(fail))!=len(fail) or type(controlled) is not bool or fail and not controlled:raise ValueError('invalid input or controlled fault')
        self.policy=policy_budget(kind,req['policy'])
        self.kind=kind;self.studio=studio;self.clock=clock;self.origin=req.get('origin','ui')
        if self.origin not in ('ui','agent'):raise ValueError('invalid request origin')
        self.reuse=req.get('reuse');self.repairs=req.get('repairs')
        if self.reuse is not None and self.reuse!='latest' and not (isinstance(self.reuse,str) and re.fullmatch(r'[a-f0-9]{32}',self.reuse)):raise ValueError('invalid reuse source')
        if self.repairs is not None and not (isinstance(self.repairs,str) and re.fullmatch(r'[a-f0-9]{32}',self.repairs)):raise ValueError('invalid repair target')
        if kind=='guardian':
            if studio.mode!='relate':raise ValueError('Release Guardian requires the native Relate workspace.')
            self.alias=raw;self.project=studio.project(raw)  # raises for unknown aliases; never a path
            self.goal=GUARDIAN_GOAL;self.raw=raw.encode('ascii');self.root_kind=None
        else:
            self.alias='';self.project=None
            self.root_kind,self.goal=KINDS[kind];self.raw=raw.encode('utf-8')
            if len(self.raw)>MAX_INPUT:raise ValueError(f'Input exceeds the {MAX_INPUT:,}-byte (128 KB) limit.')
            validate_studio_input(kind,self.raw)
        if (self.reuse or self.repairs) and studio.mode!='relate':raise ValueError('Reuse and repair require the native Relate workspace.')
        self.ignored=();self.catalog=self.get_catalog();self.allowed=tuple(t for t in self.catalog if t.id not in self.policy.excluded)
        if not set(fail)<={t.id for t in self.allowed}:raise ValueError('fault outside allowed catalog')
        self.req=json.loads(json.dumps(req));self.rid=restore['rid'] if restore else uuid.uuid4().hex
        if not re.fullmatch(r'[a-f0-9]{32}',self.rid):raise ValueError('invalid run id')
        self.folder=studio.root/self.rid
        if restore:
            if self.folder.is_symlink() or not self.folder.is_dir():raise ValueError('missing run folder')
            if restore['catalog']!=self.catalog_snapshot() or restore['mode']!=studio.mode or restore['revision']!=REVISION:raise ValueError('catalog or engine changed; start a new run')
            learn=restore.get('learn',True)
        if type(learn) is not bool:raise ValueError('invalid learn flag')
        self.learn=learn
        self.profile='controlled-studio-v1' if controlled else 'normal-studio-v1'
        self.reused_from=restore.get('reused_from') if restore else None;self.seed_dropped=restore.get('seed_dropped',[]) if restore else []
        if studio.mode=='relate':
            from .relate_runs import RelateRunStore
            from .relate_recent import RelateRecentHistory
            self.store=RelateRunStore(studio.registry,self.rid);history=RelateRecentHistory(studio.registry,self.profile,REVISION,Policy())
        else:self.store=FixtureFileStore(self.folder/'state.json');history=RecentHistory(studio.root/'history.sqlite',self.profile,REVISION,Policy())
        if not restore:
            src=self._resolve_reuse()
            self.folder.mkdir(mode=0o700)
            if src:self._seed(src)
        self.calls=list(restore['calls']) if restore else [];self.runner=engine(FixtureRegistry(self.allowed),self.store,history,adaptive=self.policy.adaptive,learn=learn,fail=tuple(fail),calls=self.calls)
        self.failure_reasons=dict(restore.get('failure_reasons',{})) if restore else {}
        for tid,fn in list(self.runner.impl.items()):
            def _capture(d,_tid=tid,_fn=fn):
                try:return _fn(d)
                except ToolFailure as exc:
                    self.failure_reasons[_tid]=str(exc) or 'provider unavailable or rejected output'
                    raise
            self.runner.impl[tid]=_capture
        self.weights={t.id:self.runner.strategy.cost(t) for t in self.allowed};self.costs={t.id:t.cost for t in self.allowed};self.approved=None;self.pending=None;self.audit=[];self.deadline=clock()+900
        if restore:
            self.pending=restore['pending'];self.audit=restore['audit'];self.deadline=restore['deadline'];self.weights=restore['weights']
    # ---------- R³ helpers ----------
    def _conn(self):
        return self.studio.registry.conn if self.studio.mode=='relate' else None
    def _resolve_reuse(self):
        src=self.repairs or self.reuse
        if not src:return None
        from .r3 import provenance
        conn=self._conn()
        if src=='latest':
            src=provenance.latest_source(conn,self.kind,self.alias,'controlled-studio-v1' if self.req['controlled'] else 'normal-studio-v1')
            return src
        rows=conn.execute('MATCH (r:RunRecord {id:$id}) RETURN r.mission AS m, r.alias AS a, r.profile AS p, r.deleted AS d, r.forgotten AS f',{'id':src}).fetchall()
        if not rows:raise ValueError('reuse source has no versioned provenance')
        r=rows[0]
        if r['m']!=self.kind or (r['a'] or '')!=self.alias or r['d']:raise ValueError('reuse source belongs to a different mission or project')
        if r['f'] and not self.repairs:raise ValueError('the input of the reuse source was forgotten; it cannot be reused')
        if r['p']!=('controlled-studio-v1' if self.req['controlled'] else 'normal-studio-v1'):raise ValueError('reuse across normal and controlled-lab profiles is not allowed')
        return src
    def _seed(self,src):
        from .r3 import provenance
        from .relate_runs import RelateRunStore
        old=RelateRunStore(self.studio.registry,src).load()
        state,dropped=provenance.seed_state(self._conn(),src,old,{t.id for t in TOOLS}-{t.id for t in self.allowed})
        if state.artifacts:
            self.store.save(state)
        self.reused_from=src;self.seed_dropped=dropped
    def inputs(self):
        if self.kind!='guardian':return {self.root_kind:self.raw}
        from .guardian.capture import capture,roots
        return roots(capture(self.project))
    def catalog_snapshot(self):
        return [dict(asdict(t),needs=list(t.needs)) for t in self.catalog]
    def snapshot(self):
        return dict(rid=self.rid,request=self.req,catalog=self.catalog_snapshot(),mode=self.studio.mode,revision=REVISION,calls=self.calls,pending=self.pending,audit=self.audit,deadline=self.deadline,weights=self.weights,learn=self.learn,failure_reasons=self.failure_reasons,reused_from=self.reused_from,seed_dropped=self.seed_dropped)
    def waiting(self):
        return {'status':'awaiting_approval','view':self.view(False,None),'proposal':{k:v for k,v in self.pending.items() if k!='signature'},'report':None}
    def get_catalog(self):
        reg=GoalRegistry(self.studio.registry if self.studio.registry else FixtureRegistry(TOOLS),self.goal,live=self.studio.mode=='relate')
        tools=reg.tools();advised=set()
        if self.studio.mode=='relate':
            from .r3.provenance import advised_tools
            advised=advised_tools(self.studio.registry.conn)
        c,self.ignored=trust(tools,reg.versions,reg.disabled,advised)
        if not c:raise ValueError('No trusted provider in the workspace graph can produce this workflow\'s report.')
        return c
    def view(self,success,error):
        state=self.store.load()
        v=build(state,'RELATE' if self.studio.mode=='relate' else 'FIXTURE_TEST_ONLY',self.allowed,self.calls,self.goal,success)
        ran=set(self.calls)
        reused=sorted(k for k,a in state.artifacts.items() if a.producer!='input' and a.producer not in ran)
        v.update(run_id=self.rid,profile=self.profile,adaptive=self.policy.adaptive,weights=self.weights,error=error,execution_mode=self.policy.mode,decisions=self.audit.copy(),spent_units=sum(self.costs[x] for x in self.calls),limits={'calls':self.policy.max_calls,'units':self.policy.max_units})
        v['r3']={'mission':self.kind,'project':self.alias or None,'origin':self.origin,'reused_from':self.reused_from,'repairs':self.repairs,
                 'reused':reused,'recomputed':sorted(ran),'invalidated':sorted(k for k,s in v['trace'] if s=='INVALIDATED'),
                 'seed_dropped':self.seed_dropped,'ignored':[list(x) for x in self.ignored],'versions':{t.id:VERSIONS.get(t.id) for t in self.allowed}}
        return v
    def gate(self,route,state):
        ids=[t.id for t in route];spent=sum(self.costs[x] for x in self.calls);units=sum(t.cost for t in route)
        if len(self.calls)+len(ids)>self.policy.max_calls or spent+units>self.policy.max_units:raise BudgetStop('route exceeds remaining execution budget')
        signature=sha256(json.dumps([ids,sorted((k,a.digest) for k,a in state.artifacts.items()),sorted(state.blocked),len(self.calls),spent],sort_keys=True).encode()).hexdigest()
        if self.policy.mode=='review' and signature!=self.approved:
            details=[{'tool':tid,'reason':self.failure_reasons.get(tid,'provider unavailable or rejected output')} for tid in sorted(state.blocked)]
            self.pending={'ticket':secrets.token_urlsafe(24),'route':ids,'route_units':units,'remaining_calls':self.policy.max_calls-len(self.calls),'remaining_units':self.policy.max_units-spent,'reason':'recovery' if state.blocked else 'initial','failure_details':details,'signature':signature}
            self.audit.append({'event':'proposed','route':ids,'reason':self.pending['reason']});raise AwaitApproval()
        self.audit.append({'event':'approved' if self.policy.mode=='review' else 'automatic','route':ids});self.approved=None
    def finish(self,success,error,report=None):
        v=self.view(success,error);trust_state=None
        if self.studio.mode=='relate':
            from .r3 import provenance
            policy=self.req['policy'] if isinstance(self.req['policy'],str) else 'custom'
            provenance.record_run(self._conn(),self.rid,mission=self.kind,alias=self.alias,goal=self.goal,success=success,profile=self.profile,
                                  policy=policy,state=self.store.load(),calls=self.calls,reused_from=self.reused_from,repairs=self.repairs)
            trust_state=provenance.run_trust(self._conn(),self.rid)
        v['trust']=trust_state
        save_new(self.folder/'view.json',v)
        if report is not None:
            with (self.folder/'report.html').open('x',encoding='utf-8',newline='') as f:f.write(report)
        return {'status':'complete' if success else 'stopped','view':v,'report':report,'trust':trust_state}
    def advance(self):
        try:
            result=self.runner.run(self.goal,self.inputs(),route_gate=self.gate)
            return self.finish(True,None,result.artifact.data.decode('utf-8'))
        except AwaitApproval:
            return self.waiting()
        except (NoPlan,SearchLimit,ToolFailure) as e:return self.finish(False,str(e))
    def decide(self,ticket,approve):
        if not self.pending or not isinstance(ticket,str) or not secrets.compare_digest(ticket,self.pending['ticket']):raise ValueError('invalid or consumed approval ticket')
        if type(approve) is not bool:raise ValueError('invalid decision')
        p=self.pending;self.pending=None
        if self.clock()>self.deadline:return self.finish(False,'approval expired')
        if not approve:self.audit.append({'event':'rejected','route':p['route']});return self.finish(False,'rejected by user')
        if self.get_catalog()!=self.catalog:return self.finish(False,'catalog changed; start a new run')
        self.approved=p['signature'];return self.advance()

class GuidedRuns:
    def __init__(self,studio,clock=time.time):
        self.studio=studio;self.clock=clock;self.mail=ApprovalStore(studio.root/'approvals.sqlite')
    def restore(self,snapshot):return Session(self.studio,snapshot['request'],self.clock,restore=snapshot)
    def commit(self,s,r):
        # Terminal rows intentionally discard private inputs/tickets.
        status='pending' if r['status']=='awaiting_approval' else r['status']
        self.mail.update(s.rid,status,s.snapshot() if status=='pending' else {'rid':s.rid})
        return r
    def prune(self):
        for rid,snapshot in self.mail.entries('pending'):
            if self.clock()>snapshot['deadline']:
                self.mail.claim(rid,snapshot)
                try:s=self.restore(snapshot);self.commit(s,s.finish(False,'approval expired'))
                except ValueError:self.mail.update(rid,'stopped',{'rid':rid})
        # Rows left 'executing' by a crashed process are never replayed; once their approval window
        # has passed they are closed so the inbox does not list them forever.
        for rid,snapshot in self.mail.entries('executing'):
            if isinstance(snapshot,dict) and isinstance(snapshot.get('deadline'),(int,float)) and self.clock()>snapshot['deadline']:
                self.mail.update(rid,'stopped',{'rid':rid,'reason':'interrupted; closed after approval window'})
    def start(self,req,*,learn=True):
        self.studio.ensure_open()
        self.prune();s=Session(self.studio,req,self.clock,learn=learn)
        try:self.mail.create(s.rid,s.snapshot())
        except BaseException:
            # Admission refused (e.g. too many pending approvals): leave no empty run folder or seeded state behind.
            try:s.folder.rmdir()
            except OSError:pass
            if s.reused_from and self.studio.mode=='relate':
                self.studio.registry.conn.execute('MATCH (a:NexusRunArtifact {run:$r}) DETACH DELETE a',{'r':s.rid})
                self.studio.registry.conn.execute('MATCH (n:NexusRun {id:$r}) DETACH DELETE n',{'r':s.rid})
            raise
        return self.commit(s,s.advance())
    def inbox(self):
        self.studio.ensure_open()
        self.prune();runs=[];unavailable=[]
        for rid,snapshot in self.mail.entries('pending'):
            try:runs.append(self.restore(snapshot).waiting())
            except ValueError as e:unavailable.append({'run_id':rid,'reason':str(e)})
        return {'runs':runs,'unavailable':unavailable,'interrupted_or_active':[rid for rid,_ in self.mail.entries('executing')]}
    def decide(self,req):
        self.studio.ensure_open()
        if not isinstance(req,dict) or set(req)!={'run_id','ticket','approve'} or not isinstance(req['run_id'],str) or not isinstance(req['ticket'],str) or type(req['approve']) is not bool:raise ValueError('invalid approval request')
        status,snapshot=self.mail.get(req['run_id'])
        if status!='pending':raise ValueError('no pending run')
        if not secrets.compare_digest(req['ticket'],snapshot['pending']['ticket']):raise ValueError('invalid or consumed approval ticket')
        self.mail.claim(req['run_id'],snapshot)
        try:s=self.restore(snapshot)
        except ValueError:
            self.mail.update(req['run_id'],'stopped',{'rid':req['run_id']});raise
        return self.commit(s,s.decide(req['ticket'],req['approve']))
