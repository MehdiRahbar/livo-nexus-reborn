"""Repeatable fail-closed gate runner, writes raw logs. Not a publication command."""
import argparse,subprocess,sys,os,json,platform,importlib.metadata as md
from pathlib import Path
from datetime import datetime,timezone
from time import monotonic

def run(output):
    out=Path(output).resolve();out.mkdir(parents=True,exist_ok=False)
    results=[]
    def check(name,args,native=False,timeout=300):
        env=dict(os.environ);env.pop('NEXUS_REQUIRE_RELATE',None)
        if native:env['NEXUS_REQUIRE_RELATE']='1'
        start=monotonic()
        try:
            p=subprocess.run([sys.executable,*args],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
            rc=p.returncode;data=p.stdout
        except subprocess.TimeoutExpired as e:
            rc=124;data=(e.stdout or b'')+b'\nTIMEOUT\n'
        (out/(name+'.txt')).write_bytes(data)
        result={'gate':name,'status':'PASS' if rc==0 else 'FAIL','exit_code':rc,'seconds':round(monotonic()-start,2)};results.append(result)
        print(json.dumps(result),flush=True)
    check('internal_suite',['-m','unittest','discover','-s','tests','-v'])
    check('native_suite',['-m','unittest','discover','-s','tests','-p','test*relate_live.py','-v'],True)
    check('native_acceptance',['-m','scripts.phase09_native_acceptance'],True)
    check('native_graph_causality',['-m','scripts.phase10_graph_proof'],True)
    check('fixture_http',['-m','scripts.phase09_http_gate'])
    versions={}
    for p in ('relate-db','Jinja2','MarkupSafe','reportlab','playwright'):
        try:versions[p]=md.version(p)
        except md.PackageNotFoundError:versions[p]=None
    # Browser and publication are separate acceptance steps; never infer readiness.
    summary={'timestamp_utc':datetime.now(timezone.utc).isoformat(),'python':sys.version,'platform':platform.platform(),'versions':versions,'automated_gates_pass':all(x['status']=='PASS' for x in results) and versions['relate-db']=='1.5.0','gates':results,'manual_remaining':['native browser E2E on Windows','dependency/license review','clean installation','official rules and eligibility','public repository and video','Devpost submission'],'contest_ready':False}
    (out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    return 0 if summary['automated_gates_pass'] else 1
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args();sys.exit(run(a.output))
