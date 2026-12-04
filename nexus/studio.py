"""Local interactive execution studio. Trusted built-in pure tools only; loopback, no CORS.
Fixture mode is explicit and never a fallback from Relate mode.

Concurrency model: connections are read and answered on bounded handler threads, but every operation that
touches the workspace (Relate connection, approval store, run folders) is executed on the single owner
thread that runs serve_forever() (the thread that must own the Relate connection). A slow or idle client
therefore never blocks other clients, and the Relate connection is never used from another thread.
"""
import argparse,json,queue,secrets,threading,time,uuid
from collections import deque
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from .contracts import FixtureRegistry
from .checkpoint import FixtureFileStore
from .graph_scope import GoalRegistry
from .independent_tools import TOOLS
from .file_tools import MAX_INPUT
from .input_validation import validate_studio_input
from .catalog_meta import BRAND_NAME,BRAND_TAGLINE,WORKFLOW_META,annotate_catalog
from .file_workflow import KINDS
from .phase6 import engine,REVISION
from .recent_history import RecentHistory,RecentStrategy,Policy
from .planner import NoPlan,SearchLimit
from .runtime import ToolFailure
from .run_view import build,save_new
from . import studio_exports
from . import graph_inspect
from .guided import GuidedRuns
from .judge_demo import run as judge_demo
from .workspace_lock import WorkspaceLease
from .trusted_catalog import trust
from .manifest import default_installed

class Studio:
    def __init__(self,root,mode,*,seed=False,projects=None):
        if mode not in ('fixture','relate'):raise ValueError('explicit mode required')
        self.root=Path(root).resolve();self.root.mkdir(parents=True,exist_ok=True);self.mode=mode;self.registry=None
        self.lease=WorkspaceLease(self.root,mode)
        try:
            from .r3.missions import default_projects
            self.projects=dict(default_projects() if projects is None else projects)
            if mode=='relate':
                from .relate_registry import RelateRegistry
                p=self.root/'studio.rl'
                if seed==p.exists():raise ValueError('seed only a new database; existing database required otherwise')
                self.registry=RelateRegistry(p)
                if seed:self.registry.seed(default_installed())
            elif seed:raise ValueError('seed is Relate only')
            self.guided=GuidedRuns(self)
        except BaseException:
            self.close();raise
    def project(self,alias):
        if not isinstance(alias,str) or alias not in self.projects:raise ValueError('Unknown project alias. Only aliases configured when the server started can be analysed.')
        return self.projects[alias]
    def close(self):
        try:
            if self.registry is not None:
                r=self.registry;self.registry=None;r.close()
        finally:self.lease.close()
    def ensure_open(self):
        if self.lease.fd is None:raise ValueError('Workspace is closed.')
    def catalog_metadata(self):
        self.ensure_open()
        tools=self.registry.tools() if self.registry is not None else default_installed()
        allowed={t.id for t in TOOLS}
        return annotate_catalog([t for t in tools if t.id in allowed])
    def has_observations(self):
        self.ensure_open()
        if self.mode=='relate':
            from .relate_recent import RelateRecentHistory
            return any(bool(RelateRecentHistory(self.registry,prof,REVISION,Policy()).snapshot()) for prof in ('normal-studio-v1','controlled-studio-v1'))
        hp=self.root/'history.sqlite'
        if not hp.exists():return False
        return any(bool(RecentHistory(hp,prof,REVISION,Policy()).snapshot()) for prof in ('normal-studio-v1','controlled-studio-v1'))
    def execute(self,req):
        """Legacy direct execution (tests and /api/run). No approvals, no provenance; prefer guided.start."""
        self.ensure_open()
        if not isinstance(req,dict) or set(req)!={'kind','input','fail','adaptive','controlled'}:raise ValueError('invalid request fields')
        kind=req['kind'];raw=req['input'];fail=req['fail'];adaptive=req['adaptive'];controlled=req['controlled']
        if not isinstance(kind,str) or kind not in KINDS or not isinstance(raw,str) or not isinstance(fail,list) or any(not isinstance(x,str) for x in fail) or len(fail)>len(TOOLS) or len(set(fail))!=len(fail) or type(adaptive) is not bool or type(controlled) is not bool:raise ValueError('invalid request')
        if fail and not controlled:raise ValueError('fault injection requires controlled lab mode')
        raw=raw.encode('utf-8');root,goal=KINDS[kind]
        if len(raw)>MAX_INPUT:raise ValueError(f'Input exceeds the {MAX_INPUT:,}-byte (128 KB) limit.')
        validate_studio_input(kind,raw)
        scope=GoalRegistry(self.registry if self.registry else FixtureRegistry(TOOLS),goal,live=self.mode=='relate');tools=scope.tools()
        catalog,_ignored=trust(tools,scope.versions,scope.disabled)
        if not catalog or not set(fail)<={t.id for t in catalog}:raise ValueError('unsupported catalog or fault')
        rid=uuid.uuid4().hex;folder=self.root/rid;folder.mkdir(mode=0o700);profile='controlled-studio-v1' if controlled else 'normal-studio-v1'
        policy=Policy()
        if self.mode=='relate':
            from .relate_runs import RelateRunStore
            from .relate_recent import RelateRecentHistory
            store=RelateRunStore(self.registry,rid);history=RelateRecentHistory(self.registry,profile,REVISION,policy)
        else:store=FixtureFileStore(folder/'state.json');history=RecentHistory(self.root/'history.sqlite',profile,REVISION,policy)
        calls=[];success=False;error=None;report=None
        weights={t.id:RecentStrategy(history,adaptive=adaptive,learn=False).cost(t) for t in catalog}
        try:
            outcome=engine(FixtureRegistry(catalog),store,history,adaptive=adaptive,fail=tuple(fail),calls=calls).run(goal,{root:raw});success=True;report=outcome.artifact.data.decode('utf-8')
        except (NoPlan,SearchLimit,ToolFailure) as e:error=str(e)
        view=build(store.load(),'RELATE' if self.mode=='relate' else 'FIXTURE_TEST_ONLY',catalog,calls,goal,success)
        view.update(run_id=rid,profile=profile,adaptive=adaptive,weights=weights,error=error)
        save_new(folder/'view.json',view)
        if report is not None:
            with (folder/'report.html').open('x',encoding='utf-8',newline='') as f:f.write(report)
        return {'view':view,'report':report}

MAX_BODY=MAX_INPUT*6+4096
DRAIN_MAX=4*1024*1024
MAX_CONNECTIONS=32
AGENT_SUBMITS_PER_MINUTE=20
JOB_TIMEOUT=180

# Endpoint permission classes. The UI token may call everything; the agent token only AGENT_PATHS.
UI_PATHS={'/api/run','/api/run/inspect','/api/history','/api/pdf','/api/guided/start','/api/guided/decide','/api/guided/inbox','/api/judge/demo',
          '/api/route','/api/fragility','/api/lab/state','/api/lab/preview','/api/lab/apply','/api/recall/state','/api/recall/advisory',
          '/api/recall/withdraw','/api/recall/repair','/api/trust/inventory','/api/trust/forget','/api/trust/delete','/api/arena/run','/api/arena/last','/api/missions'}
AGENT_PATHS={'/api/graph/runs','/api/graph/run','/api/graph/lineage','/api/graph/catalog','/api/agent/missions','/api/agent/submit',
             '/api/agent/status','/api/agent/result','/api/agent/trust'}

class _Job:
    __slots__=('fn','done','result','error')
    def __init__(self,fn):self.fn=fn;self.done=threading.Event();self.result=None;self.error=None

class Server(ThreadingHTTPServer):
    daemon_threads=True
    request_queue_size=64
    def __init__(self,studio,port=0):
        self.studio=studio;self.token=secrets.token_urlsafe(32);self.agent_token=secrets.token_urlsafe(32)
        self.jobs=queue.Queue();self.owner_ident=None;self.slots=threading.BoundedSemaphore(MAX_CONNECTIONS)
        self.agent_lock=threading.Lock();self.agent_times=deque();self.stopping=False
        super().__init__(('127.0.0.1',port),Handler);self.origin=f'http://127.0.0.1:{self.server_port}'
    # ---- connection handling (handler threads) ----
    def get_request(self):
        sock,addr=super().get_request();sock.settimeout(10);return sock,addr
    def process_request(self,request,client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request);return
        try:super().process_request(request,client_address)
        except BaseException:
            self.slots.release();raise
    def process_request_thread(self,request,client_address):
        try:super().process_request_thread(request,client_address)
        finally:self.slots.release()
    def handle_error(self,request,client_address):
        import sys
        if isinstance(sys.exc_info()[1],(ConnectionError,TimeoutError)):return
        super().handle_error(request,client_address)
    # ---- single owner thread ----
    def serve_forever(self,poll_interval=0.02):
        self.owner_ident=threading.get_ident()
        try:super().serve_forever(poll_interval)
        finally:
            self.stopping=True
            self._drain_jobs(RuntimeError('server stopping'))
    def service_actions(self):
        while True:
            try:job=self.jobs.get_nowait()
            except queue.Empty:return
            try:job.result=job.fn()
            except BaseException as e:job.error=e
            finally:job.done.set()
    def _drain_jobs(self,err):
        while True:
            try:job=self.jobs.get_nowait()
            except queue.Empty:return
            job.error=err;job.done.set()
    def call(self,fn):
        """Run fn on the owner thread and return its result (re-raising its exception)."""
        if self.owner_ident is None or threading.get_ident()==self.owner_ident:return fn()
        if self.stopping:raise RuntimeError('server stopping')
        job=_Job(fn);self.jobs.put(job)
        if not job.done.wait(JOB_TIMEOUT):raise RuntimeError('workspace operation timed out')
        if job.error is not None:raise job.error
        return job.result
    def agent_rate_ok(self):
        now=time.monotonic()
        with self.agent_lock:
            while self.agent_times and now-self.agent_times[0]>60:self.agent_times.popleft()
            if len(self.agent_times)>=AGENT_SUBMITS_PER_MINUTE:return False
            self.agent_times.append(now);return True

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,status,data,ctype='application/json; charset=utf-8'):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=True).encode()
        self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-src 'self' about:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'");self.end_headers();self.wfile.write(data)
    def host_ok(self):return self.headers.get('Host')==self.server.origin.removeprefix('http://')
    def do_GET(self):
        if not self.host_ok():self.send(403,{'error':'invalid host'});return
        path=self.path.split('?',1)[0]
        if path=='/api/config':
            st=self.server.studio;srv=self.server
            def cfg():
                from .r3.missions import mission_list
                return {'token':srv.token,'agent_token':srv.agent_token,'origin':srv.origin,
                        'mode':'RELATE' if st.mode=='relate' else 'FIXTURE_TEST_ONLY','pdf':studio_exports.available(),'brand':BRAND_NAME,'tagline':BRAND_TAGLINE,
                        'workflows':list(WORKFLOW_META.values()),'catalog':st.catalog_metadata(),'has_recent_history':st.has_observations(),
                        'missions':mission_list(st)}
            try:self.send(200,self.server.call(cfg))
            except Exception:self.send(503,{'error':'workspace unavailable'})
            return
        assets={'/':('index.html','text/html'),'/studio.js':('studio.js','text/javascript'),'/r3.js':('r3.js','text/javascript'),'/studio.css':('studio.css','text/css')}
        if path not in assets:self.send(404,{'error':'not found'});return
        name,ctype=assets[path];self.send(200,(Path(__file__).with_name('studio_assets')/name).read_bytes(),ctype+'; charset=utf-8')
    def _auth(self,path):
        if not self.host_ok() or self.headers.get('Origin')!=self.server.origin:return None
        tok=self.headers.get('X-Nexus-Token','')
        if secrets.compare_digest(tok,self.server.token):return 'ui'
        if secrets.compare_digest(tok,self.server.agent_token):return 'agent' if path in AGENT_PATHS else 'forbidden'
        return None
    def _discard_body(self):
        self.close_connection=True
        try:n=int(self.headers.get('Content-Length','0'))
        except ValueError:return
        if not 0<n<=DRAIN_MAX:return
        # Bounded in size and time: a client that announces more than it sends is not waited for.
        self.connection.settimeout(1.0)
        try:
            while n>0:
                chunk=self.rfile.read1(min(65536,n)) if hasattr(self.rfile,'read1') else self.rfile.read(min(65536,n))
                if not chunk:break
                n-=len(chunk)
        except OSError:
            pass
    def do_POST(self):
        path=self.path
        role=self._auth(path)
        # Rejections still consume a bounded body first; replying before reading it makes Windows reset the
        # connection and the client then sees an abort instead of the 403/404 reason.
        if role is None:self._discard_body();self.send(403,{'error':'origin or token rejected'});return
        if role=='forbidden':self._discard_body();self.send(403,{'error':'agent token is not allowed to call this endpoint (human-only action)'});return
        if path not in UI_PATHS and path not in AGENT_PATHS:self._discard_body();self.send(404,{'error':'not found'});return
        try:
            n=int(self.headers.get('Content-Length','-1'))
            if n>MAX_BODY:
                self._discard_body()
                raise ValueError(f'Request body exceeds {MAX_BODY:,}-byte limit.')
            if not 0<n or self.headers.get_content_type()!='application/json' or self.headers.get('Transfer-Encoding'):raise ValueError('invalid body')
            req=json.loads(self.rfile.read(n))
            if path=='/api/agent/submit' and not self.server.agent_rate_ok():
                self.send(429,{'error':f'agent submission rate limit ({AGENT_SUBMITS_PER_MINUTE}/minute) reached'});return
            result=self.server.call(lambda:dispatch(self.server,path,req,role))
            if isinstance(result,tuple):
                self.send(200,result[0],result[1]);return
        except (ValueError,UnicodeError,TypeError) as e:self.send(400,{'error':str(e)});return
        except Exception:
            # Keep paths/stack traces out of the browser; stderr retains diagnostics.
            import traceback;traceback.print_exc();self.send(500,{'error':'execution or storage failed; see local console'});return
        self.send(200,result)

def _only(req,keys,name):
    if not isinstance(req,dict) or set(req)!=set(keys):raise ValueError('invalid '+name+' request')
    return req

def _trusted_or_block(studio,rid):
    if studio.mode!='relate':return None
    from .r3.provenance import run_trust
    return run_trust(studio.registry.conn,rid)

def dispatch(server,path,req,role):
    """All workspace work. Always executed on the owner thread."""
    st=server.studio
    from .r3 import api as r3api
    if path.startswith('/api/agent/'):return r3api.agent(server,path,req)
    if path=='/api/history':
        if req!={}:raise ValueError('invalid history request')
        runs=studio_exports.history(st.root)
        return {'runs':r3api.annotate_history(st,runs)}
    if path=='/api/run/inspect':
        _only(req,{'run_id'},'run inspect')
        res=studio_exports.inspect_run(st.root,req['run_id'])
        return r3api.gate_inspect(st,req['run_id'],res)
    if path=='/api/graph/runs':
        if not isinstance(req,dict) or not set(req)<={'limit'}:raise ValueError('invalid graph runs request')
        return graph_inspect.list_runs(st,req.get('limit',30))
    if path=='/api/graph/run':
        _only(req,{'run_id'},'graph run');return graph_inspect.inspect_run_graph(st,req['run_id'])
    if path=='/api/graph/lineage':
        _only(req,{'run_id','kind'},'graph lineage');return graph_inspect.explain_artifact_lineage(st,req['run_id'],req['kind'])
    if path=='/api/graph/catalog':
        if req!={}:raise ValueError('invalid graph catalog request')
        return graph_inspect.catalog_status(st)
    if path=='/api/pdf':
        _only(req,{'run_id'},'PDF')
        t=_trusted_or_block(st,req['run_id'])
        if t and t['status']=='stale':raise ValueError('Export blocked: this result is under recall review ('+t['explanation']+').')
        return (studio_exports.pdf(st.root,req['run_id']),'application/pdf')
    if path=='/api/judge/demo':
        if req!={}:raise ValueError('invalid demo request')
        return judge_demo(st)
    if path=='/api/guided/inbox':
        if req!={}:raise ValueError('invalid inbox request')
        return st.guided.inbox()
    if path=='/api/guided/start':return st.guided.start(req)
    if path=='/api/guided/decide':return st.guided.decide(req)
    if path=='/api/run':return st.execute(req)
    return r3api.ui(server,path,req)

def _parse_project(s):
    alias,sep,path=s.partition('=')
    if not sep:raise argparse.ArgumentTypeError('use ALIAS=FOLDER')
    from .guardian.capture import validate_project,CaptureError
    try:return validate_project(alias.strip(),path.strip())
    except CaptureError as e:raise argparse.ArgumentTypeError(str(e))

def main():
    p=argparse.ArgumentParser(description='LIVO Nexus Reborn local studio')
    p.add_argument('--mode',choices=('fixture','relate'),required=True);p.add_argument('--workspace',required=True);p.add_argument('--seed',action='store_true');p.add_argument('--port',type=int,default=8765)
    p.add_argument('--project',action='append',type=_parse_project,default=[],metavar='ALIAS=FOLDER',help='extra read-only project folder for Release Guardian (repeatable)')
    p.add_argument('--agent-token-file',help='write the scoped MCP agent token to this file (never the UI token)')
    a=p.parse_args()
    from .r3.missions import default_projects
    projects=dict(default_projects());projects.update({x.alias:x for x in a.project})
    s=Studio(a.workspace,a.mode,seed=a.seed,projects=projects)
    try:
        with Server(s,a.port) as server:
            if a.agent_token_file:
                tf=Path(a.agent_token_file);tf.write_text(server.agent_token,encoding='ascii')
            print(server.origin,flush=True)
            try:server.serve_forever()
            except KeyboardInterrupt:pass
    finally:s.close()
if __name__=='__main__':main()
