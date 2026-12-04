"""Durable local approval mailbox; atomic claims, never replay an interrupted claim.
Trusted local workspace only. SQLite holds coordination, not graph execution data.
"""
import json, sqlite3
from contextlib import closing

class ApprovalStore:
    def __init__(self,path):
        self.path=path
        with closing(self.connect()) as c,c:
            c.execute('CREATE TABLE IF NOT EXISTS approvals (rid TEXT PRIMARY KEY, status TEXT NOT NULL, snapshot TEXT NOT NULL)')
    def connect(self):
        c=sqlite3.connect(self.path,timeout=5)
        # Overwrite freed pages so discarded pending inputs do not linger in the file.
        c.execute('PRAGMA secure_delete=ON')
        return c
    def create(self,rid,snapshot):
        with closing(self.connect()) as c,c:
            # Serialize capacity check and admission.
            c.execute('BEGIN IMMEDIATE')
            if c.execute("SELECT count(*) FROM approvals WHERE status='pending'").fetchone()[0]>=8:raise ValueError('too many pending approvals')
            c.execute('INSERT INTO approvals VALUES (?,?,?)',(rid,'executing',json.dumps(snapshot)))
    def update(self,rid,status,snapshot):
        with closing(self.connect()) as c,c:
            if c.execute("UPDATE approvals SET status=?,snapshot=? WHERE rid=? AND status='executing'",(status,json.dumps(snapshot),rid)).rowcount!=1:raise ValueError('run not claimed')
    def get(self,rid):
        with closing(self.connect()) as c:
            row=c.execute('SELECT status,snapshot FROM approvals WHERE rid=?',(rid,)).fetchone()
        return (row[0],json.loads(row[1])) if row else (None,None)
    def claim(self,rid,snapshot):
        with closing(self.connect()) as c,c:
            if c.execute("UPDATE approvals SET status='executing' WHERE rid=? AND status='pending' AND snapshot=?",(rid,json.dumps(snapshot))).rowcount!=1:raise ValueError('approval already consumed or changed')
    def entries(self,status):
        with closing(self.connect()) as c:
            return [(r,json.loads(s)) for r,s in c.execute('SELECT rid,snapshot FROM approvals WHERE status=? ORDER BY rowid',(status,))]
