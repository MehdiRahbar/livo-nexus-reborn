"""Bounded pure-tool execution with persisted receipts; no external side effects."""
from hashlib import sha256
import json
from time import perf_counter_ns
from .checkpoint import Store
from .evidence import Artifact
from .planner import plan, NoPlan
from .runtime import Outcome, ToolFailure

class DurableEngine:
    def __init__(self, registry, implementations, validators, semantic_check, store:Store, revision:str, *, strategy=None):
        if not revision or not callable(semantic_check): raise ValueError('revision and semantic verifier required')
        self.registry=registry; self.impl=dict(implementations); self.validators=dict(validators); self.check=semantic_check; self.store=store; self.revision=revision; self.strategy=strategy
    def _valid(self,k,b):
        return k in self.validators and self.validators[k](b)
    def run(self,goal,inputs:dict[str,bytes],max_failures=20,max_states=10000, *, route_gate=None):
        if max_failures<0: raise ValueError('negative failure budget')
        catalog=tuple(sorted(self.registry.tools(),key=lambda t:t.id)); by_id={t.id:t for t in catalog}
        if len(by_id)!=len(catalog): raise ValueError('duplicate tool ID')
        # Pin the catalog to one immutable view for the duration of this run.
        class Catalog:
            def tools(self): return catalog
        scope=sha256(json.dumps([self.revision,[(t.id,t.needs,t.gives,t.cost) for t in catalog]],sort_keys=True).encode()).hexdigest()
        if self.strategy is not None: scope=self.strategy.scope(self.revision,catalog)
        state=self.store.load()
        if state.scope!=scope:
            state.artifacts.clear();state.blocked.clear();state.trace.clear();state.scope=scope
        if self.strategy is not None: state.blocked.intersection_update(by_id)
        roots={}
        for k,b in inputs.items():
            if not isinstance(b,bytes) or not self._valid(k,b): raise ValueError('invalid trusted input: '+k)
            roots[k]=Artifact.make(k,b)
        # Rebuild only from trusted roots and independently revalidated receipts.
        old=state.artifacts; accepted=dict(roots); pending={k:a for k,a in old.items() if k not in roots}
        while pending:
            progress=False
            for k,a in list(pending.items()):
                t=by_id.get(a.producer)
                if not t or t.gives!=k or a.kind!=k or not a.intact() or not self._valid(k,a.data) or tuple(sorted(x for x,_ in a.inputs))!=tuple(sorted(t.needs)):
                    del pending[k];continue
                if not set(t.needs)<=accepted.keys():continue
                deps={n:accepted[n] for n in t.needs}
                if any(deps[n].digest!=d for n,d in a.inputs) or not self.check(t,a.data,deps):
                    del pending[k];continue
                accepted[k]=a;del pending[k];progress=True
            if not progress:break
        invalid=sorted(k for k in old if k not in accepted or old[k]!=accepted[k])
        for k in invalid:state.trace.append((k,'INVALIDATED'))
        state.artifacts=accepted
        self.store.save(state)
        if len(state.blocked)>max_failures: raise ToolFailure('failure budget exhausted')
        while goal not in accepted:
            route=plan(Catalog(),set(accepted),goal,state.blocked,max_states,cost_of=self.strategy.cost if self.strategy is not None else None)
            if not route: raise NoPlan('empty route')
            if route_gate is not None: route_gate(route, state)
            for t in route:
                deps={k:accepted[k] for k in t.needs}
                started=perf_counter_ns()
                try:
                    if t.id not in self.impl:raise ToolFailure('missing implementation')
                    result=self.impl[t.id]({k:a.data for k,a in deps.items()})
                    if not isinstance(result,bytes) or not self._valid(t.gives,result) or not self.check(t,result,deps):raise ToolFailure('rejected output')
                except ToolFailure:
                    state.blocked.add(t.id);state.trace.append((t.id,'BLOCKED'));self.store.save(state)
                    if self.strategy is not None: self.strategy.record(t,False,perf_counter_ns()-started)
                    if len(state.blocked)>max_failures:raise ToolFailure('failure budget exhausted')
                    break
                accepted[t.gives]=Artifact.make(t.gives,result,((k,a.digest) for k,a in deps.items()),t.id)
                state.trace.append((t.id,'PASS'));self.store.save(state)
                if self.strategy is not None: self.strategy.record(t,True,perf_counter_ns()-started)
        return Outcome(accepted[goal],tuple(state.trace),frozenset(state.blocked))
