from dataclasses import dataclass
from hashlib import sha256

@dataclass(frozen=True,slots=True)
class Artifact:
    kind:str
    data:bytes
    digest:str
    inputs:tuple[tuple[str,str],...]
    producer:str
    @classmethod
    def make(cls,kind,data,inputs=(),producer='input'):
        if not isinstance(data,bytes): raise TypeError('bytes required')
        return cls(kind,data,sha256(data).hexdigest(),tuple(inputs),producer)
    def intact(self): return sha256(self.data).hexdigest()==self.digest

def invalidate(artifacts:dict[str,Artifact], roots:set[str])->set[str]:
    """Dependency closure via actual receipt edges, not mere task order."""
    bad=set(roots)
    while True:
        more={k for k,a in artifacts.items() if not a.intact() or any(p in bad or p not in artifacts or artifacts[p].digest!=d for p,d in a.inputs)}
        if more<=bad: break
        bad |= more
    for k in bad: artifacts.pop(k,None)
    return bad
