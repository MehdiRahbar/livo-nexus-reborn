"""Actual HTTP integration without a browser."""
import json,tempfile,threading,urllib.request,urllib.error
from nexus.studio import Studio,Server

def main():
 with tempfile.TemporaryDirectory() as d:
  s=Studio(d,'fixture')
  with Server(s) as server:
   t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
   def post(path,body,token=server.token):
    req=urllib.request.Request(server.origin+path,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Origin':server.origin,'X-Nexus-Token':token});return json.load(urllib.request.urlopen(req,timeout=60))
   try:
    for path in ['/api/judge/demo','/api/guided/inbox']:
     try:post(path,{},'bad');raise AssertionError('unauthorized request accepted')
     except urllib.error.HTTPError as e:assert e.code==403
    demo=post('/api/judge/demo',{});assert demo['passed'] and demo['mode']=='FIXTURE_TEST_ONLY'
    a=post('/api/guided/start',{'kind':'text','input':'Nexus keeps the outcome.','fail':[],'controlled':False,'policy':'guided'});assert post('/api/guided/inbox',{})['runs']==[a]
    c=post('/api/guided/decide',{'run_id':a['view']['run_id'],'ticket':a['proposal']['ticket'],'approve':True});assert c['view']['success'];assert not post('/api/guided/inbox',{})['runs']
   finally:server.shutdown();t.join();s.close()
 print('PASS: actual HTTP demo, inbox, approval, and unauthorized-request rejection')
if __name__=='__main__':main()
