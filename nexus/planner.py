from heapq import heappush, heappop
from .contracts import Tool, Registry

class NoPlan(RuntimeError): pass
class SearchLimit(RuntimeError): pass

def plan(registry: Registry, available: set[str], goal: str, blocked: set[str], max_states: int=10000, *, cost_of=None) -> tuple[Tool,...]:
    """Uniform-cost bounded search over sets of verified capability types.
    Distinct alternative providers supported; monotonic pure single-output tools only.
    """
    if max_states < 1: raise ValueError('max_states must be positive')
    tools=sorted(registry.tools(),key=lambda t:t.id)
    if len({t.id for t in tools}) != len(tools): raise ValueError('duplicate tool ID')
    weights={t.id:(t.cost if cost_of is None else cost_of(t)) for t in tools}
    if any(type(c) is not int or c<=0 for c in weights.values()): raise ValueError("invalid planning weight")
    start=frozenset(available); queue=[(0,0,start,())]; best={start:0}; serial=0; visited=0
    while queue:
        cost,_,state,path=heappop(queue)
        if best[state]!=cost: continue
        visited+=1
        if visited>max_states: raise SearchLimit('state budget exhausted; feasibility unknown')
        if goal in state: return path
        for t in tools:
            if t.id in blocked or t.gives in state or not set(t.needs)<=state: continue
            nxt=state|{t.gives}; c=cost+weights[t.id]
            if c>=best.get(nxt,float('inf')): continue
            best[nxt]=c; serial+=1; heappush(queue,(c,serial,nxt,path+(t,)))
    raise NoPlan(f'no declared pure-tool path to {goal}')
