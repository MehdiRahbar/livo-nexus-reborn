"""Equal catalog / verifier / inputs / failure schedule. Controlled faults, not external products."""
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter
from time import perf_counter_ns
from .phase5 import engine,REVISION
from .contracts import FixtureRegistry
from .checkpoint import FixtureFileStore
from .independent_tools import TOOLS
from .graph_scope import GoalRegistry
from .evolution import History,Strategy,key
from .file_verify import expected_html
import json

CAT=GoalRegistry(FixtureRegistry(TOOLS),'sales_html',live=False).tools()
PROFILE='controlled-jinja-outage-v1'

def episode(base,h,i,fail,adaptive,learn):
    raw=f'item,amount_cents\nTea,{i}\nCoffee,250\nTea,-25\n'.encode();calls=[];start=perf_counter_ns()
    o=engine(FixtureRegistry(CAT),FixtureFileStore(base),h,adaptive=adaptive,learn=learn,fail=('csv_jinja_direct',) if fail else (),calls=calls).run('sales_html',{'csv':raw})
    expected=expected_html('Sales report',{'Rows':3,'Total cents':i+225,'Unique items':2})
    costs={t.id:t.cost for t in CAT}
    return {'success':o.artifact.data==expected,'calls':calls,'blocked':len(o.blocked),'base_cost':sum(costs[x] for x in calls),'elapsed_ns':perf_counter_ns()-start}

def run(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    h=History(root/'history.sqlite',PROFILE,REVISION)
    if h.snapshot():raise ValueError('benchmark requires fresh directory')
    # Training and heldout schedules disjoint; no learning during evaluation.
    training=[episode(root/f'train{i}.json',h,i,True,False,True) for i in range(8)]
    strategy=Strategy(h,learn=False)
    tests=[];totals={m:Counter() for m in ('static','adaptive')}
    for i in range(12):
        failed=i%4!=0;row={'case':100+i,'injected_primary_failure':failed}
        for mode in ('static','adaptive') if i%2==0 else ('adaptive','static'):
            v=episode(root/f'{mode}{i}.json',h,100+i,failed,mode=='adaptive',False);row[mode]=v
            c=totals[mode];c['success']+=v['success'];c['calls']+=len(v['calls']);c['blocked_attempts']+=v['blocked'];c['base_cost']+=v['base_cost'];c['elapsed_ns']+=v['elapsed_ns']
        tests.append(row)
    return {'scope':'FIXTURE_TEST_ONLY; actual subprocess file tools, injected primary failures, identical catalog and verifier, no Relate or external competitor runtime; cost is declared units not money','training_cases':len(training),'heldout_cases':len(tests),'catalog':[t.id for t in CAT],'learned_weights':{t.id:strategy.cost(t) for t in CAT},'history':{k:vars(v) for k,v in h.snapshot().items()},'totals':{m:dict(c) for m,c in totals.items()},'cases':tests}

if __name__=='__main__':
    with TemporaryDirectory() as d: print(json.dumps(run(d),indent=2,sort_keys=True))
