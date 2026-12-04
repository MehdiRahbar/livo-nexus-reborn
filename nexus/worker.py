"""Fixed allowlisted worker; launched with -I and no inherited app secrets."""
import sys,json,base64
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from nexus.file_tools import run,MAX_OUTPUT

def main():
    tool,src,dst=sys.argv[1:]
    req=json.loads(Path(src).read_bytes());d={k:base64.b64decode(v,validate=True) for k,v in req.items()}
    b=run(tool,d)
    if len(b)>MAX_OUTPUT:raise ValueError('output limit')
    Path(dst).write_bytes(b)
if __name__=='__main__':main()
