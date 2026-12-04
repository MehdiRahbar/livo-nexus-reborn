"""Reproducible synthetic benchmark; not a comparison with named competitor products."""
from collections import Counter
from random import Random
from .contracts import Tool,FixtureRegistry
from .runtime import Engine,ToolFailure
from .planner import NoPlan
from .evidence import Artifact
import json

# Every route computes the same integer transformation (+2 then *3).
# Alternate decomposition is chosen only if its capabilities are available.
TOOLS=(Tool('direct',('raw',),'goal',1),Tool('backup',('raw',),'goal',2),Tool('add',('raw',),'plus',1),Tool('multiply',('plus',),'goal',2),Tool('triple',('raw',),'times',1),Tool('offset',('times',),'goal',3))
OPS={'direct':lambda x:(x+2)*3,'backup':lambda x:(x+2)*3,'add':lambda x:x+2,'multiply':lambda x:x*3,'triple':lambda x:x*3,'offset':lambda x:x+6}

def number(b):
    try:return str(int(b)).encode()==b
    except (ValueError,TypeError):return False

def verify(t,b,deps):return int(b)==OPS[t.id](int(next(iter(deps.values())).data))

def scenario(seed,available,mode):
    x=Random(seed).randint(-1000,1000);calls=[]
    def wrap(t):
        def run(d):
            calls.append(t.id)
            if t.id not in available:raise ToolFailure('unavailable')
            return str(OPS[t.id](int(next(iter(d.values()))))).encode()
        return run
    catalog=TOOLS if mode=='dynamic' else TOOLS[:2] if mode=='fallback' else TOOLS[:1]
    e=Engine(FixtureRegistry(catalog),{t.id:wrap(t) for t in catalog},{k:number for k in ('raw','goal','plus','times')},verify)
    try:
        o=e.run('goal',{'raw':Artifact.make('raw',str(x).encode())});return int(o.artifact.data)==(x+2)*3,len(calls)
    except NoPlan:return False,len(calls)

def run():
    # Exhaustive availability combinations (64) x two independent input values.
    modes=('fixed','fallback','dynamic');counts={m:Counter() for m in modes}
    feasible=0;total=0
    for mask in range(1<<len(TOOLS)):
        a={t.id for i,t in enumerate(TOOLS) if mask&(1<<i)}
        possible=bool(a&{'direct','backup'} or {'add','multiply'}<=a or {'triple','offset'}<=a)
        for seed in (mask,mask+64):
            feasible+=possible;total+=1
            for m in modes:
                success,calls=scenario(seed,a,m);c=counts[m];c['success']+=success;c['calls']+=calls;c['false_success']+=success and not possible;c['recoverable_missed']+=possible and not success;c['infeasible_correctly_rejected']+=not possible and not success
    return {'scope':'synthetic pure integer fixture; not Relate, not real competitor benchmark','scenarios':total,'feasible':feasible,'infeasible':total-feasible,'modes':{m:dict(counts[m]) for m in modes}}
if __name__=='__main__':print(json.dumps(run(),indent=2,sort_keys=True))
