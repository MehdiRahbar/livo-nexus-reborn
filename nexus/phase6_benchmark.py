"""Controlled outage-to-recovery experiment; equal catalog, actual worker calls, no external competitors."""
from tempfile import TemporaryDirectory
from pathlib import Path
from time import perf_counter_ns
import json
from .contracts import FixtureRegistry
from .graph_scope import GoalRegistry
from .independent_tools import TOOLS
from .recent_history import RecentHistory,Policy,RecentStrategy
from .phase6 import engine,REVISION
from .checkpoint import FixtureFileStore
from .file_verify import expected_html
CAT=GoalRegistry(FixtureRegistry(TOOLS),'sales_html',live=False).tools();RAW=b'item,amount_cents\nTea,100\nCoffee,250\n';DIRECT='csv_jinja_direct'
def run(root):
    p=Path(root);now=[100000000];h=RecentHistory(p/'history.sqlite','controlled-benchmark',REVISION,Policy(window=4,ttl_seconds=10),lambda:now[0]);reg=FixtureRegistry(CAT);expected=expected_html('Sales report',{'Rows':2,'Total cents':350,'Unique items':2});cost={t.id:t.cost for t in CAT}
    def case(name,fail,adaptive,learn):
        calls=[];start=perf_counter_ns();weights={t.id:RecentStrategy(h,adaptive=adaptive,learn=False).cost(t) for t in CAT};o=engine(reg,FixtureFileStore(p/name),h,adaptive=adaptive,learn=learn,fail=(DIRECT,) if fail else (),calls=calls).run('sales_html',{'csv':RAW})
        return {'name':name,'success':o.artifact.data==expected,'calls':calls,'blocked':sorted(o.blocked),'cost_units':sum(cost[x] for x in calls),'elapsed_ns':perf_counter_ns()-start,'weights':weights}
    train=[case(f'train{i}',True,False,True) for i in range(3)];rows=[]
    for name,failed in [('outage',True),('early_recovery',False),('expired_history',False)]:
        if name=='expired_history':now[0]+=10001
        a=case(name+'-static',failed,False,False);b=case(name+'-adaptive',failed,True,False);rows.append({'case':name,'static':a,'adaptive':b})
    assert all(x['success'] for x in train) and all(x[m]['success'] for x in rows for m in ('static','adaptive'))
    assert DIRECT not in rows[0]['adaptive']['calls'] and DIRECT in rows[0]['static']['blocked'];assert DIRECT not in rows[1]['adaptive']['calls'];assert DIRECT in rows[2]['adaptive']['calls']
    return {'scope':'FIXTURE_TEST_ONLY; actual local worker calls; injected outage; accelerated clock for TTL; same catalog and input; not Relate or third-party benchmark','policy':{'window':4,'ttl_seconds':10},'training':train,'evaluation':rows}
if __name__=='__main__':
    with TemporaryDirectory() as d:print(json.dumps(run(d),indent=2))
