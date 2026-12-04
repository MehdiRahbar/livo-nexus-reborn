from .contracts import Tool, FixtureRegistry
from .runtime import Engine, ToolFailure
from .evidence import Artifact
import json

TOOLS=(Tool('clean',('raw',),'clean'),Tool('direct',('clean',),'report'),Tool('summarize',('clean',),'summary'),Tool('render',('summary',),'report'))
def parse(data): return json.loads(data.decode())
def valid_numbers(data):
    try:
        x=parse(data); return isinstance(x,list) and bool(x) and all(type(n)==int for n in x)
    except (ValueError,UnicodeError): return False

def valid_summary(data):
    try:
        x=parse(data); return isinstance(x,dict) and set(x)=={'count','total'} and type(x['count'])==int and x['count']>0 and type(x['total'])==int
    except (ValueError,UnicodeError): return False

def valid_report(data):
    try:
        parts=data.decode().split(':'); return len(parts)==3 and parts[0]=='REPORT' and int(parts[1])>0 and str(int(parts[2]))==parts[2]
    except (ValueError,UnicodeError): return False

def summary(d):
    x=parse(d['clean']); return json.dumps({'count':len(x),'total':sum(x)},sort_keys=True).encode()
def render(d):
    x=parse(d['summary']); return f"REPORT:{x['count']}:{x['total']}".encode()
def independent_check(t,result,deps):
    # Independently recompute the expected result for this bounded demo domain.
    if t.gives=='clean': return parse(result)==sorted(parse(deps['raw'].data))
    if t.gives=='summary':
        values=parse(deps['clean'].data); x=parse(result)
        return x['count']==len(values) and x['total']==sum(values)
    if t.gives=='report':
        if 'clean' in deps:
            values=parse(deps['clean'].data); count,total=len(values),sum(values)
        else:
            x=parse(deps['summary'].data); count,total=x['count'],x['total']
        return result==f'REPORT:{count}:{total}'.encode()
    return False

def demo(registry,fail=False):
    def direct(d):
        if fail: raise ToolFailure('injected unavailable tool')
        return render({'summary':summary(d)})
    engine=Engine(registry,{'clean':lambda d:json.dumps(sorted(parse(d['raw']))).encode(),'direct':direct,'summarize':summary,'render':render},{'raw':valid_numbers,'clean':valid_numbers,'summary':valid_summary,'report':valid_report},semantic_check=independent_check)
    state={'raw':Artifact.make('raw',b'[4,2,9]')}
    return engine.run('report',state),state
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--fixture',action='store_true');p.add_argument('--db');p.add_argument('--seed',action='store_true');p.add_argument('--fail',action='store_true');a=p.parse_args()
    if a.fixture and not a.db and not a.seed: reg=FixtureRegistry(TOOLS)
    elif a.db and not a.fixture:
        from .relate_registry import RelateRegistry
        reg=RelateRegistry(a.db)
        if a.seed: reg.seed(TOOLS)
    else: p.error('explicit --fixture (test only) or --db PATH required')
    try:
        result,_=demo(reg,a.fail);print(json.dumps({'mode':'FIXTURE_TEST_ONLY' if a.fixture else 'RELATE','output':result.artifact.data.decode(),'trace':result.trace,'blocked':sorted(result.blocked)}))
    finally:
        if not a.fixture: reg.close()
