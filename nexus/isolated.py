"""Process boundary for trusted pure plugins, NOT an adversarial-code sandbox."""
from pathlib import Path
from base64 import b64encode
import json,os,subprocess,sys,tempfile
from .file_tools import TOOLS,MAX_OUTPUT
from .runtime import ToolFailure
ALLOWED=frozenset(t.id for t in TOOLS)

def invoke(tool,d,timeout=3):
    return _invoke(tool,d,timeout,ALLOWED,'worker.py')

def invoke_v4(tool,d,timeout=3):
    from .independent_tools import TOOLS as V4
    return _invoke(tool,d,timeout,frozenset(t.id for t in V4),'worker_v4.py')

GUARDIAN_MAX=6_000_000  # Guardian bundles: <= 2 MiB captured text, base64 + canonical JSON overhead

def limit_for(tool):
    return GUARDIAN_MAX if tool.startswith('rg_') else MAX_OUTPUT

def _invoke(tool,d,timeout,allowed,worker_name):
    if tool not in allowed:raise ToolFailure('unknown tool')
    if not 0<timeout<=60:raise ValueError('timeout bounds')
    lim=limit_for(tool)
    if tool.startswith('rg_'):timeout=max(timeout,15)
    if any(not isinstance(v,bytes) or len(v)>lim for v in d.values()) or sum(map(len,d.values()))>3*lim:raise ToolFailure('input limit')
    worker=Path(__file__).with_name(worker_name).resolve()
    try:
        with tempfile.TemporaryDirectory(prefix='nexus-worker-') as work:
            src=Path(work)/'in.json';dst=Path(work)/'out.bin'
            src.write_text(json.dumps({k:b64encode(v).decode('ascii') for k,v in d.items()}),encoding='utf-8')
            # Windows needs SystemRoot; do not forward API keys or PYTHONPATH.
            env={k:os.environ[k] for k in ('SYSTEMROOT','WINDIR','SYSTEMDRIVE') if k in os.environ}
            result=subprocess.run([sys.executable,'-I',str(worker),tool,str(src),str(dst)],cwd=work,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=timeout,check=False)
            if result.returncode!=0 or not dst.is_file():raise ToolFailure('worker failed')
            with dst.open('rb') as f:b=f.read(lim+1)
            if len(b)>lim:raise ToolFailure('output limit')
            return b
    except subprocess.TimeoutExpired as e:raise ToolFailure('worker timeout') from e
    except OSError as e:raise ToolFailure('worker IO failure') from e
