"""Real files, explicit storage mode, no overwrite of inputs or arbitrary commands."""
import argparse,json,os,tempfile
from pathlib import Path
from .contracts import FixtureRegistry
from .checkpoint import FixtureFileStore
from .durable import DurableEngine
from .file_tools import TOOLS,MAX_INPUT
from .file_verify import valid,verify
from .isolated import invoke
from .runtime import ToolFailure

KINDS={'csv':('csv','sales_html'),'text':('text','text_html'),'config':('config','config_html')}
def engine(reg,store,fail=(),calls=None,timeout=3):
    def wrap(t):
        def work(d):
            if calls is not None:calls.append(t.id)
            if t.id in fail:raise ToolFailure('injected unavailability')
            return invoke(t.id,d,timeout)
        return work
    kinds={t.gives for t in TOOLS}|{'csv','text'}
    return DurableEngine(reg,{t.id:wrap(t) for t in TOOLS},{k:lambda b,k=k:valid(k,b) for k in kinds},verify,store,'file-workflows-v1')

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--fixture-file');g.add_argument('--db');p.add_argument('--seed',action='store_true');p.add_argument('--fail',action='append',choices=[t.id for t in TOOLS],default=[]);p.add_argument('--kind',required=True,choices=('csv','text'));p.add_argument('--input',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    src=Path(a.input).resolve();dst=Path(a.output).resolve();storepath=Path(a.db or a.fixture_file).resolve()
    if len({src,dst,storepath})!=3:p.error('input, output and state must differ')
    if any(x.exists() and y.exists() and os.path.samefile(x,y) for x,y in ((src,dst),(src,storepath),(dst,storepath))):p.error('aliased files')
    if a.seed and a.fixture_file:p.error('--seed requires --db')
    if dst.exists():p.error('output exists; choose new path')
    with src.open('rb') as f:raw=f.read(MAX_INPUT+1)
    if len(raw)>MAX_INPUT:p.error('input exceeds limit')
    reg=None
    if a.fixture_file:reg=FixtureRegistry(TOOLS);store=FixtureFileStore(storepath)
    else:
        from .relate_registry import RelateRegistry
        from .relate_checkpoint import RelateStore
        reg=RelateRegistry(storepath);store=RelateStore(reg)
    calls=[]
    try:
        if a.seed:reg.seed(TOOLS)
        root,goal=KINDS[a.kind];o=engine(reg,store,a.fail,calls).run(goal,{root:raw})
        # Exclusive creation, no clobber; report itself can be regenerated from checkpoint.
        with dst.open('xb') as f:f.write(o.artifact.data)
        print(json.dumps({'mode':'FIXTURE_TEST_ONLY' if a.fixture_file else 'RELATE','calls':calls,'trace':o.trace,'blocked':sorted(o.blocked),'sha256':o.artifact.digest,'output':str(dst)}))
    finally:
        if a.db:reg.close()
if __name__=='__main__':main()
