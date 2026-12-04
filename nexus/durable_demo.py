import argparse,json
from .contracts import FixtureRegistry
from .checkpoint import FixtureFileStore
from .durable import DurableEngine
from .demo import TOOLS,parse,summary,render,valid_numbers,valid_summary,valid_report,independent_check
from .runtime import ToolFailure

def engine(reg,store,fail=False,revision='demo-v2',calls=None):
    def direct(d):
        if fail:raise ToolFailure('injected failure')
        return render({'summary':summary(d)})
    funcs={'clean':lambda d:json.dumps(sorted(parse(d['raw']))).encode(),'direct':direct,'summarize':summary,'render':render}
    if calls is not None:
        def track(k,f):
            def wrapped(d):calls.append(k);return f(d)
            return wrapped
        funcs={k:track(k,v) for k,v in funcs.items()}
    return DurableEngine(reg,funcs,{'raw':valid_numbers,'clean':valid_numbers,'summary':valid_summary,'report':valid_report},independent_check,store,revision)

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--fixture-file');g.add_argument('--db');p.add_argument('--seed',action='store_true');p.add_argument('--fail',action='store_true');p.add_argument('--raw',default='[4,2,9]');a=p.parse_args();calls=[]
    if a.fixture_file:
        if a.seed:p.error('--seed only with --db')
        reg=FixtureRegistry(TOOLS);store=FixtureFileStore(a.fixture_file)
    else:
        from .relate_registry import RelateRegistry
        from .relate_checkpoint import RelateStore
        reg=RelateRegistry(a.db);store=RelateStore(reg)
    try:
        if a.seed:reg.seed(TOOLS)
        result=engine(reg,store,a.fail,calls=calls).run('report',{'raw':a.raw.encode()})
        print(json.dumps({'mode':'FIXTURE_TEST_ONLY' if a.fixture_file else 'RELATE','output':result.artifact.data.decode(),'calls_this_process':calls,'history':result.trace,'blocked':sorted(result.blocked)}))
    finally:
        if a.db:reg.close()
if __name__=='__main__':main()
