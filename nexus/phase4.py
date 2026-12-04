"""Phase-04 local runner. Explicit fixture or Relate; no silent fallback."""
import argparse,json,os
from pathlib import Path
from .contracts import FixtureRegistry
from .checkpoint import FixtureFileStore
from .independent_tools import TOOLS
from .file_tools import MAX_INPUT
from .file_verify import valid,verify
from .file_workflow import KINDS
from .durable import DurableEngine
from .isolated import invoke_v4
from .graph_scope import GoalRegistry
from .runtime import ToolFailure
from .planner import NoPlan,SearchLimit
from .run_view import build,save_new,dashboard

def engine(reg,store,fail=(),calls=None,timeout=5):
    def wrapper(t):
        def f(d):
            if calls is not None:calls.append(t.id)
            if t.id in fail:raise ToolFailure('injected unavailable')
            return invoke_v4(t.id,d,timeout)
        return f
    from .guardian import ROOT_KINDS
    kinds={t.gives for t in TOOLS}|{'csv','text','config'}|set(ROOT_KINDS)
    return DurableEngine(reg,{t.id:wrapper(t) for t in TOOLS},{k:lambda b,k=k:valid(k,b) for k in kinds},verify,store,'phase4-independent-v1')

def main(*, adaptive_runner=False):
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--fixture-file');g.add_argument('--db');p.add_argument('--seed',action='store_true');p.add_argument('--kind',required=True,choices=KINDS);p.add_argument('--input',required=True);p.add_argument('--output',required=True);p.add_argument('--view',required=True);p.add_argument('--dashboard',required=True);p.add_argument('--fail',action='append',choices=[t.id for t in TOOLS],default=[]);
    if adaptive_runner:
        p.add_argument("--history",help="fixture mode only; SQLite observation history");p.add_argument("--profile",required=True);p.add_argument("--static",action="store_true");p.add_argument("--no-learn",action="store_true")
    a=p.parse_args()
    if adaptive_runner:
        if bool(a.history)!=bool(a.fixture_file):p.error("--history is required for fixture mode only")
        if a.fail and not a.profile.startswith("controlled-"):p.error("injected failures require controlled- profile")
    src,state,out,view,dash=(Path(s).resolve() for s in (a.input,a.db or a.fixture_file,a.output,a.view,a.dashboard));paths=[src,state,out,view,dash]
    if adaptive_runner and a.history:paths.append(Path(a.history).resolve())
    if len(set(paths))!=len(paths) or any(x.exists() and y.exists() and os.path.samefile(x,y) for i,x in enumerate(paths) for y in paths[i+1:]):p.error('aliased files')
    if any(x.exists() for x in (out,view,dash)):p.error('output exists; choose fresh paths')
    if a.seed and (not a.db or state.exists()):p.error('--seed requires new --db')
    if a.db and not a.seed and not state.exists():p.error('database missing; use --seed')
    with src.open('rb') as f:raw=f.read(MAX_INPUT+1)
    if len(raw)>MAX_INPUT:p.error('input too large')
    mode='RELATE' if a.db else 'FIXTURE_TEST_ONLY';root,goal=KINDS[a.kind]
    if not valid(root,raw):p.error('invalid input')
    if a.db:
        from .relate_registry import RelateRegistry
        from .relate_checkpoint import RelateStore
        reg=RelateRegistry(state);store=RelateStore(reg)
    else:reg=FixtureRegistry(TOOLS);store=FixtureFileStore(state)
    try:
        if a.seed:reg.seed(TOOLS)
        scoped=GoalRegistry(reg,goal,live=bool(a.db));catalog=scoped.tools()
        # Refuse unexpected external providers or altered contracts; this version is allowlisted.
        if not catalog or any(t not in TOOLS for t in catalog):raise ValueError('unsupported goal catalog')
        pinned=FixtureRegistry(catalog);calls=[];success=False;error=None
        try:
            if adaptive_runner:
                from .phase5 import engine as adaptive_engine, REVISION
                from .evolution import History
                from .relate_history import RelateHistory
                history=RelateHistory(reg,a.profile,REVISION) if a.db else History(Path(a.history).resolve(),a.profile,REVISION)
                runner=adaptive_engine(pinned,store,history,adaptive=not a.static,learn=not a.no_learn,fail=a.fail,calls=calls)
            else:runner=engine(pinned,store,a.fail,calls)
            result=runner.run(goal,{root:raw});success=True
        except (NoPlan,SearchLimit,ToolFailure) as exc:error=str(exc)
        v=build(store.load(),mode,catalog,calls,goal,success)
        if success:
            with out.open('xb') as f:f.write(result.artifact.data)
        save_new(view,v)
        with dash.open('xb') as f:f.write(dashboard(v))
        print(json.dumps({'mode':mode,'success':success,'calls':calls,'blocked':v['blocked'],'error':error,'view':str(view)}))
        return 0 if success else 2
    finally:
        if a.db:reg.close()
if __name__=='__main__':raise SystemExit(main())
