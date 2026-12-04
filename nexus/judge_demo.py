"""One-click controlled experiment. Real executions, not prerecorded success.
All three arms use the same input, catalog, and nonadaptive policy.
"""
from hashlib import sha256
from time import perf_counter_ns

INPUT='item,amount_cents\nTea,100\nCoffee,250\nTea,-25\n'
CASES=(('normal',[]),('repaired',['csv_jinja_direct']),('unrecoverable',['csv_jinja_direct','csv_render']))

def run(studio):
    results={};timings={}
    for label,fail in CASES:
        start=perf_counter_ns()
        results[label]=studio.guided.start({'kind':'csv','input':INPUT,'fail':fail,'controlled':True,'policy':{'mode':'auto','adaptive':False,'max_calls':12,'max_units':24,'excluded':[]}},learn=False)
        timings[label]=round((perf_counter_ns()-start)/1e6,2)
    normal,repair,stop=(results[k] for k,_ in CASES)
    same=normal['report'] is not None and repair['report']==normal['report']
    no_repeat=repair['view']['calls'].count('csv_clean')==1
    safe_stop=stop['status']=='stopped' and stop['report'] is None
    checks={'identical_report':same,'cleaned_once':no_repeat,'no_invalid_report':safe_stop,'normal_verified':normal['view']['success'],'repair_verified':repair['view']['success'],'primary_failed':'csv_jinja_direct' in repair['view']['blocked']}
    return {'mode':'RELATE' if studio.mode=='relate' else 'FIXTURE_TEST_ONLY','cases':results,'checks':checks,'passed':all(checks.values()),'elapsed_ms':timings,'report_sha256':sha256(normal['report'].encode()).hexdigest() if normal['report'] is not None else None}
