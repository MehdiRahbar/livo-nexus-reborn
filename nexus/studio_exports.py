"""Optional PDF derivative of a verified HTML report. Never an execution proof itself."""
from hashlib import sha256
from pathlib import Path
from io import BytesIO
import re,importlib.util
from .catalog_meta import BRAND_NAME,classify_terminal_status,workflow_for_goal
from .run_view import load
from .file_verify import expected_html

def available():return importlib.util.find_spec('reportlab') is not None

def run_dir(root,rid):
    if not isinstance(rid,str) or not re.fullmatch(r'[0-9a-f]{32}',rid):raise ValueError('invalid run id')
    p=Path(root)/rid
    if p.is_symlink() or not p.is_dir():raise ValueError('unknown run')
    return p

def history(root,limit=30):
    paths=[p for p in Path(root).iterdir() if p.is_dir() and not p.is_symlink() and re.fullmatch(r'[0-9a-f]{32}',p.name)]
    result=[]
    for p in sorted(paths,key=lambda p:p.stat().st_mtime,reverse=True)[:limit]:
        try:
            if (p/'view.json').is_symlink():continue
            v=load(p/'view.json')
            rid=v.get('run_id')
            if rid!=p.name:continue
            tampered=False
            exportable=False
            if v.get('success'):
                try:
                    report_data(root,rid)
                    exportable=True
                except (ValueError,OSError):
                    tampered=True
            kind,label,reason=classify_terminal_status(v,tampered=tampered)
            entry={k:v.get(k) for k in ('run_id','mode','goal','success','profile')}
            entry.update({
                'workflow_id':workflow_for_goal(v.get('goal')),
                'status_kind':kind,
                'status_label':label,
                'status_reason':reason,
                'exportable':exportable,
                'calls_count':len(v.get('calls',[])),
                'blocked_count':len(v.get('blocked',[])),
            })
            result.append(entry)
        except (ValueError,OSError,TypeError):continue
    return result

def inspect_run(root,rid):
    p=run_dir(root,rid)
    if (p/'view.json').is_symlink():raise ValueError('invalid report path')
    v=load(p/'view.json')
    if v.get('run_id')!=rid:raise ValueError('unknown run')
    tampered=False
    report=None
    if v.get('success'):
        try:
            report_data(root,rid)
            report=(p/'report.html').read_text(encoding='utf-8')
        except (ValueError,OSError):
            tampered=True
    kind,label,reason=classify_terminal_status(v,tampered=tampered)
    return {
        'status':'tampered' if tampered else ('complete' if v.get('success') else 'stopped'),
        'view':v,
        'report':report,
        'tampered':tampered,
        'status_kind':kind,
        'status_label':label,
        'status_reason':reason,
        'workflow_id':workflow_for_goal(v.get('goal')),
    }

def report_data(root,rid):
    p=run_dir(root,rid)
    if any((p/n).is_symlink() for n in ('view.json','report.html')):raise ValueError('invalid report path')
    v=load(p/'view.json')
    if v.get('run_id')!=rid or not v['success']:raise ValueError('no verified report')
    if v['goal']=='rg_report_html':return _guardian_report_data(p,v)
    goal=v['goal'];title,keys={'sales_html':('Sales report',{'Rows','Total cents','Unique items'}),'text_html':('Text report',{'Words','Unique words','Longest word length'}),'config_html':('Config audit report',{'Passed checks','Total checks','Warnings'})}.get(goal,(None,None))
    if title is None:raise ValueError('unsupported report')
    with (p/'report.html').open('rb') as f:b=f.read(4097)
    a=next((a for a in v['artifacts'] if a['kind']==goal),None)
    if not a or not a['intact'] or sha256(b).hexdigest()!=a['sha256']:raise ValueError('report receipt mismatch')
    matches=re.findall(rb'<tr><th>([^<]+)</th><td>(-?[0-9]+)</td></tr>',b)
    values={k.decode('ascii'):int(n) for k,n in matches}
    if len(matches)!=3 or set(values)!=keys or expected_html(title,values)!=b:raise ValueError('noncanonical report')
    return v,title,values,a['sha256']

GUARDIAN_MAX=1_000_000
def _guardian_report_data(p,v):
    """Release Guardian report: byte receipt must match; summary rows parsed from the canonical summary table."""
    with (p/'report.html').open('rb') as f:b=f.read(GUARDIAN_MAX+1)
    a=next((a for a in v['artifacts'] if a['kind']=='rg_report_html'),None)
    if len(b)>GUARDIAN_MAX or not a or not a['intact'] or sha256(b).hexdigest()!=a['sha256'] or not b.startswith(b'<!doctype html>'):raise ValueError('report receipt mismatch')
    m=re.search(rb'<table class="summary">(.*?)</table>',b,re.S)
    if not m:raise ValueError('noncanonical report')
    from html import unescape
    rows=[(unescape(k.decode()),unescape(x.decode())) for k,x in re.findall(rb'<tr><th>([^<]+)</th><td>([^<]*)</td></tr>',m.group(1))]
    issues=[unescape(re.sub(rb'<[^>]+>',b'',x).decode()) for x in re.findall(rb'<li>(.*?)</li>',b.split(b'<h2>Issues</h2>',1)[1].split(b'</ul>',1)[0])] if b'<h2>Issues</h2>' in b else []
    return v,'Release readiness report',dict(rows,_issues=issues),a['sha256']

def pdf(root,rid):
    if not available():raise ValueError('PDF export requires optional ReportLab package')
    from reportlab.pdfgen import canvas
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    v,title,values,digest=report_data(root,rid);buf=BytesIO();c=canvas.Canvas(buf,pagesize=A4,invariant=1);w,h=A4
    c.setTitle(BRAND_NAME+' | '+title);c.setFillColor(HexColor('#151821'));c.rect(0,h-180,w,180,fill=1,stroke=0);c.setFillColor(HexColor('#D9B878'));c.setFont('Helvetica-Bold',11);c.drawString(48,h-47,BRAND_NAME.upper()+'  /  EVIDENCE VAULT');c.setFillColor(HexColor('#FFFFFF'));c.setFont('Times-Roman',32);c.drawString(48,h-100,title);c.setFont('Helvetica',11);c.drawString(48,h-130,'Derived from recorded verified HTML · '+v['mode']);y=h-230
    issues=values.pop('_issues',None)
    for k,n in (values.items() if issues is not None else sorted(values.items())):
        c.setFillColor(HexColor('#EFF0F2'));c.roundRect(48,y-39,w-96,60,8,fill=1,stroke=0);c.setFillColor(HexColor('#242936'));c.setFont('Helvetica',12);c.drawString(64,y-12,k);c.setFont('Helvetica-Bold',18 if issues is not None else 21);c.drawRightString(w-64,y-15,str(n)[:48]);y-=70
    if issues:
        c.setFillColor(HexColor('#242936'));c.setFont('Helvetica-Bold',11);c.drawString(48,y-6,'Issues (first 14)');y-=22;c.setFont('Helvetica',8)
        for line in issues[:12]:
            c.drawString(48,y,line[:120]);y-=12
        y-=10
    c.setFillColor(HexColor('#242936'));c.setFont('Helvetica-Bold',11);c.drawString(48,y-13,'Source receipt');c.setFont('Helvetica',10);c.drawString(48,y-32,'Run: '+rid);c.setFont('Courier',8);c.drawString(48,y-50,digest);c.setFont('Helvetica',9);c.drawString(48,58,'Local receipt consistency only. Not a signed audit trail or independent PDF proof.');c.showPage();c.save();return buf.getvalue()
