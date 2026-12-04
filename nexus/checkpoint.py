"""Versioned snapshots; JSON disk backend is an explicit fixture, not Relate."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol
from base64 import b64encode, b64decode
import json, os, tempfile
from .evidence import Artifact

@dataclass
class Checkpoint:
    artifacts: dict[str,Artifact] = field(default_factory=dict)
    blocked: set[str] = field(default_factory=set)
    trace: list[tuple[str,str]] = field(default_factory=list)
    scope: str = ''

class Store(Protocol):
    def load(self)->Checkpoint: ...
    def save(self, state:Checkpoint)->None: ...

def encode(s):
    return {'version':1,'scope':s.scope,'blocked':sorted(s.blocked),'trace':s.trace,'artifacts':[{ 'kind':k,'data':b64encode(a.data).decode('ascii'),'digest':a.digest,'inputs':list(a.inputs),'producer':a.producer} for k,a in sorted(s.artifacts.items())]}

def decode(d):
    if d['version']!=1 or not isinstance(d['scope'],str): raise ValueError('unsupported checkpoint')
    a={}
    for r in d['artifacts']:
        k=r['kind']
        if k in a: raise ValueError('duplicate artifact')
        a[k]=Artifact(k,b64decode(r['data'],validate=True),r['digest'],tuple(tuple(x) for x in r['inputs']),r['producer'])
    if not all(isinstance(x,str) for x in d['blocked']): raise ValueError('invalid blocked list')
    trace=[tuple(x) for x in d['trace']]
    if any(len(x)!=2 or not all(isinstance(y,str) for y in x) for x in trace): raise ValueError('invalid trace')
    return Checkpoint(a,set(d['blocked']),trace,d['scope'])

class FixtureFileStore:
    """Single-owner fixture; atomic replace, no multi-process lock or power-loss claim."""
    def __init__(self,path): self.path=Path(path)
    def load(self):
        if not self.path.exists(): return Checkpoint()
        return decode(json.loads(self.path.read_text(encoding='utf-8')))
    def save(self,state):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(dir=self.path.parent,prefix='.nexus-')
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:
                json.dump(encode(state),f,sort_keys=True);f.flush();os.fsync(f.fileno())
            os.replace(tmp,self.path)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
