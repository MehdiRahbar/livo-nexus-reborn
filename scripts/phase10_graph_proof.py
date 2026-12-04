"""Native graph causality proof. Fresh disposable workspace, no fixture fallback.
Same input/policy; no injected failure; only change is a Cypher catalog edit.
"""
import json,tempfile
from hashlib import sha256
from nexus.studio import Studio
from nexus.judge_demo import INPUT

def main():
    req={'kind':'csv','input':INPUT,'fail':[],'adaptive':False,'controlled':False}
    with tempfile.TemporaryDirectory(prefix='nexus-graph-proof-') as d:
        s=Studio(d,'relate',seed=True)
        try:
            a=s.execute(req)
            assert a['view']['success'] and a['view']['calls']==['csv_clean','csv_jinja_direct'],a['view']
            s.registry.conn.execute('MATCH (t:Tool {id:$id}) DETACH DELETE t',{'id':'csv_jinja_direct'})
            b=s.execute(req)
            assert b['view']['success'] and b['view']['calls']==['csv_clean','csv_sqlite_summary','csv_render'],b['view']
            assert a['report']==b['report'] and a['report'] is not None
            count=s.registry.conn.execute('MATCH (t:Tool {id:$id}) RETURN count(t) AS n',{'id':'csv_jinja_direct'}).single()['n']
            assert count==0
        finally:s.close()
        s=Studio(d,'relate')
        try:
            c=s.execute(req)
            assert c['view']['success'] and c['view']['calls']==b['view']['calls'] and c['report']==a['report']
            print(json.dumps({'mode':'RELATE','passed':True,'fault_injection':False,'original_calls':a['view']['calls'],'changed_calls':b['view']['calls'],'reopened_calls':c['view']['calls'],'same_report_sha256':sha256(a['report'].encode()).hexdigest(),'graph_provider_count_after_delete':count},indent=2))
        finally:s.close()
if __name__=='__main__':main()
