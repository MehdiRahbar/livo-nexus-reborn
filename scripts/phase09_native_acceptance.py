"""Mandatory native acceptance — no fallback; requires pinned Relate + Jinja2.
Run from project root in a new Python environment: python -m scripts.phase09_native_acceptance
"""
import tempfile,json
from nexus.studio import Studio
from nexus.judge_demo import run,INPUT

def main():
 with tempfile.TemporaryDirectory(prefix='nexus-native-') as d:
  s=Studio(d,'relate',seed=True)
  try:
   demo=run(s);assert demo['mode']=='RELATE' and demo['passed'],demo['checks']
   a=s.guided.start({'kind':'csv','input':INPUT,'fail':['csv_jinja_direct'],'controlled':True,'policy':'guided'})
   assert a['status']=='awaiting_approval'
  finally:s.close()
  s=Studio(d,'relate')
  try:
   assert s.guided.inbox()['runs'][0]['proposal']==a['proposal']
   b=s.guided.decide({'run_id':a['view']['run_id'],'ticket':a['proposal']['ticket'],'approve':True});assert b['status']=='awaiting_approval'
  finally:s.close()
  s=Studio(d,'relate')
  try:
   c=s.guided.decide({'run_id':b['view']['run_id'],'ticket':b['proposal']['ticket'],'approve':True});assert c['status']=='complete' and c['view']['success'] and c['view']['calls'].count('csv_clean')==1
   print(json.dumps({'mode':'RELATE','demo_checks':demo['checks'],'guided_restart':True,'calls':c['view']['calls']},indent=2))
  finally:s.close()
if __name__=='__main__':main()
