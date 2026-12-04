"""Shared, bounded recent history. Fixture SQLite telemetry is not Relate."""
from dataclasses import dataclass
from contextlib import closing
from pathlib import Path
import sqlite3,time
from .evolution import key, Stats, Strategy

@dataclass(frozen=True)
class Policy:
    window:int=8
    ttl_seconds:int=3600
    min_samples:int=3
    penalty:int=12
    latency_unit_ms:int=0
    def __post_init__(self):
        for value,lo,hi in ((self.window,1,100),(self.ttl_seconds,1,86400*30),(self.min_samples,1,self.window),(self.penalty,0,100),(self.latency_unit_ms,0,60000)):
            if type(value) is not int or not lo<=value<=hi:raise ValueError('invalid policy')

def validate(profile,revision):
    if not all(isinstance(x,str) and 0<len(x)<=128 for x in (profile,revision)):raise ValueError('invalid history namespace')
def observation(ok,elapsed_ns):
    if type(ok) is not bool or type(elapsed_ns) is not int or not 0<=elapsed_ns<=10**15:raise ValueError('invalid observation')

def summarize(rows,policy,now):
    result={}; buckets={}
    for contract,ok,elapsed,stamp in rows:
        if not now-policy.ttl_seconds*1000<=stamp<=now:continue
        a=buckets.setdefault(contract,[])
        if len(a)<policy.window:a.append((ok,elapsed))
    for k,a in buckets.items():result[k]=Stats(sum(x[0] for x in a),len(a)-sum(x[0] for x in a),sum(x[1] for x in a))
    return result

class RecentHistory:
    def __init__(self,path,profile,revision,policy=Policy(),clock=None):
        validate(profile,revision);self.path=Path(path);self.profile=profile;self.revision=revision;self.policy=policy;self.clock=clock or (lambda:time.time_ns()//1_000_000)
        with closing(self.connect()) as c,c:
            c.execute('CREATE TABLE IF NOT EXISTS recent(id INTEGER PRIMARY KEY,profile TEXT,revision TEXT,contract TEXT,ok INTEGER,elapsed INTEGER,stamp INTEGER)')
            c.execute('CREATE INDEX IF NOT EXISTS recent_scope ON recent(profile,revision,contract,id)')
    def connect(self):return sqlite3.connect(self.path,timeout=5)
    def record(self,t,ok,elapsed_ns):
        observation(ok,elapsed_ns);p=(self.profile,self.revision,key(t))
        with closing(self.connect()) as c,c:
            c.execute('INSERT INTO recent(profile,revision,contract,ok,elapsed,stamp) VALUES (?,?,?,?,?,?)',p+(int(ok),elapsed_ns,self.clock()))
            # Bound persisted observations per contract; keep up to max supported window.
            c.execute('DELETE FROM recent WHERE profile=? AND revision=? AND contract=? AND id NOT IN (SELECT id FROM recent WHERE profile=? AND revision=? AND contract=? ORDER BY id DESC LIMIT 100)',p+p)
    def snapshot(self):
        now=self.clock()
        with closing(self.connect()) as c:
            rows=c.execute('SELECT contract,ok,elapsed,stamp FROM recent WHERE profile=? AND revision=? AND stamp BETWEEN ? AND ? ORDER BY id DESC',(self.profile,self.revision,now-self.policy.ttl_seconds*1000,now)).fetchall()
        return summarize(rows,self.policy,now)

class RecentStrategy(Strategy):
    def __init__(self,history,*,adaptive=True,learn=True):
        self.policy=history.policy
        super().__init__(history,adaptive=adaptive,learn=learn,min_samples=self.policy.min_samples,penalty=self.policy.penalty)
    def cost(self,t):
        cost=super().cost(t);s=self.stats.get(key(t),Stats());n=s.ok+s.failed
        if self.adaptive and n>=self.min_samples and self.policy.latency_unit_ms:
            cost+=min(10,s.elapsed_ns//(n*self.policy.latency_unit_ms*1_000_000))
        return cost
