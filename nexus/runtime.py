from .planner import plan, NoPlan
from .evidence import Artifact, invalidate
from .contracts import Registry
from dataclasses import dataclass
from typing import Callable

class ToolFailure(RuntimeError): pass
@dataclass(frozen=True)
class Outcome:
    artifact:Artifact
    trace:tuple[tuple[str,str],...]
    blocked:frozenset[str]

class Engine:
    """Pure functions only. No external effects, untrusted code, or automatic retries."""
    def __init__(self,registry:Registry,implementations:dict[str,Callable],validators:dict[str,Callable],semantic_check:Callable|None=None):
        self.registry=registry; self.impl=dict(implementations); self.validators=dict(validators); self.semantic_check=semantic_check
    def run(self,goal:str,artifacts:dict[str,Artifact],max_failures:int=20)->Outcome:
        trace=[]; blocked=set(); invalidate(artifacts,set())
        for k,a in list(artifacts.items()):
            if k!=a.kind or k not in self.validators or not self.validators[k](a.data): invalidate(artifacts,{k})
        while goal not in artifacts:
            path=plan(self.registry,set(artifacts),goal,blocked)
            if not path: raise NoPlan('empty route without verified goal')
            for t in path:
                try:
                    if t.id not in self.impl or t.gives not in self.validators: raise ToolFailure('undeclared implementation or validator')
                    deps={k:artifacts[k] for k in t.needs}
                    result=self.impl[t.id]({k:a.data for k,a in deps.items()})
                    if not isinstance(result,bytes) or not self.validators[t.gives](result): raise ToolFailure('output rejected')
                    if self.semantic_check is not None and not self.semantic_check(t, result, deps): raise ToolFailure('semantic check rejected')
                    artifacts[t.gives]=Artifact.make(t.gives,result,((k,a.digest) for k,a in deps.items()),t.id)
                    trace.append((t.id,'PASS'))
                except ToolFailure:
                    blocked.add(t.id); trace.append((t.id,'BLOCKED'))
                    if len(blocked)>max_failures: raise ToolFailure('failure budget exhausted')
                    break
        return Outcome(artifacts[goal],tuple(trace),frozenset(blocked))
