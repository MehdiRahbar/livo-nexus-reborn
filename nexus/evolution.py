"""Bounded reliability learning, not model training. SQLite is telemetry only, not Relate.
A dedicated local trusted history file, separated by deployment profile and revision.
No observations from cached receipts. Learning can alter ordering, never eligibility or verification.
"""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json,sqlite3
from contextlib import contextmanager,closing

@dataclass(frozen=True)
class Stats:
    ok:int=0
    failed:int=0
    elapsed_ns:int=0

def key(t):
    return json.dumps([t.id,sorted(t.needs),t.gives],separators=(',',':'))

class History:
    def __init__(self,path,profile,revision):
        if not profile or not revision or len(profile)>128 or len(revision)>128:raise ValueError('invalid history namespace')
        self.path=Path(path);self.profile=profile;self.revision=revision
        with self._connect() as c:
            c.execute('CREATE TABLE IF NOT EXISTS observations(profile TEXT,revision TEXT,contract TEXT,ok INTEGER NOT NULL CHECK(ok IN (0,1)),elapsed INTEGER NOT NULL CHECK(elapsed>=0))')
            c.execute('CREATE INDEX IF NOT EXISTS observation_scope ON observations(profile,revision,contract)')
    @contextmanager
    def _connect(self):
        with closing(sqlite3.connect(self.path,timeout=5)) as c:
            with c:yield c
    def record(self,t,ok,elapsed_ns):
        if type(ok) is not bool or type(elapsed_ns) is not int or not 0<=elapsed_ns<=10**15:raise ValueError('invalid observation')
        with self._connect() as c:
            c.execute('INSERT INTO observations VALUES (?,?,?,?,?)',(self.profile,self.revision,key(t),int(ok),elapsed_ns))
    def snapshot(self):
        with self._connect() as c:
            rows=c.execute('SELECT contract,sum(ok),count(*)-sum(ok),sum(elapsed) FROM observations WHERE profile=? AND revision=? GROUP BY contract',(self.profile,self.revision)).fetchall()
        return {k:Stats(o,f,e) for k,o,f,e in rows}

class Strategy:
    """Snapshot at start; bounded penalty from observed error rate. No latency claim.
    Explicit revision must change on any change to tool implementation or verification semantics.
    Existing receipts are independently checked against currently declared contracts.
    """
    def __init__(self,history,*,adaptive=True,learn=True,min_samples=3,penalty=12):
        if type(min_samples) is not int or min_samples<1 or type(penalty) is not int or not 0<=penalty<=100:raise ValueError('invalid policy')
        self.history=history;self.adaptive=adaptive;self.learn=learn;self.min_samples=min_samples;self.penalty=penalty
        self.stats=history.snapshot()
    def scope(self,revision,catalog):
        if revision!=self.history.revision:raise ValueError('history revision mismatch')
        return sha256(json.dumps(['phase5-revalidate',revision,self.history.profile]).encode()).hexdigest()
    def cost(self,t):
        s=self.stats.get(key(t),Stats());n=s.ok+s.failed
        if not self.adaptive or n<self.min_samples:return t.cost
        # Smoothed failure probability, integer rounding up, max penalty bounded.
        return t.cost+(self.penalty*(s.failed+1)+n+1)//(n+2)
    def record(self,t,ok,elapsed_ns):
        if self.learn:self.history.record(t,ok,elapsed_ns)
