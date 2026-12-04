"""Fixed phase-04 worker. No arbitrary code or module names accepted."""
import sys,json,base64
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from nexus.independent_tools import run
from nexus.file_tools import MAX_OUTPUT

def main():
    tool,src,dst=sys.argv[1:]
    d={k:base64.b64decode(v,validate=True) for k,v in json.loads(Path(src).read_bytes()).items()}
    result=run(tool,d)
    if len(result)>(6_000_000 if tool.startswith('rg_') else MAX_OUTPUT):raise ValueError('output limit')
    Path(dst).write_bytes(result)
if __name__=='__main__':main()
