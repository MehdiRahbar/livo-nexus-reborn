"""Independent domain checks; no invocation of producer implementation.
Trusted local code, not a separate security domain. Canonical HTML only.
"""
import csv,io,json,re,unicodedata
from .file_tools import MAX_INPUT,MAX_OUTPUT
from .input_validation import validate_text_bytes
from .config_audit import CONFIG_REPORT_KEYS,evaluate_rules_independent,parse_config_bytes

KEYS={'sales_stats':{'Rows','Total cents','Unique items'},'text_stats':{'Words','Unique words','Longest word length'},'config_findings':CONFIG_REPORT_KEYS}
def valid(kind,b):
    if isinstance(kind,str) and kind.startswith('rg_'):
        from .guardian.verify import valid as guardian_valid
        return guardian_valid(kind,b)
    if not isinstance(b,bytes) or len(b)>MAX_OUTPUT:return False
    try:
        if kind in ('csv','text','config'):
            if len(b)>MAX_INPUT:return False
            if kind=='text':
                validate_text_bytes(b,allow_empty=True)
                return True
            if kind=='config':
                parse_config_bytes(b)
                return True
            parse_csv(b);return True
        if kind.endswith('_html'):return b.startswith(b'<!doctype html>')
        if kind=='config_entries':
            parse_config_bytes(b);return True
        v=json.loads(b)
        if kind=='rows':return isinstance(v,list) and len(v)<=2000 and all(isinstance(r,list) and len(r)==2 and isinstance(r[0],str) and 0<len(r[0])<=100 and type(r[1]) is int and abs(r[1])<10**9 for r in v)
        if kind=='words':return isinstance(v,list) and len(v)<=16000 and all(isinstance(x,str) and 0<len(x)<=128 for x in v)
        return isinstance(v,dict) and set(v)==KEYS[kind] and all(type(x) is int for x in v.values())
    except (ValueError,UnicodeError,KeyError,TypeError,csv.Error):return False

def parse_csv(b):
    r=csv.DictReader(io.StringIO(b.decode('utf-8-sig'),newline=''),strict=True)
    if r.fieldnames!=['item','amount_cents']:raise ValueError('header')
    out=[]
    for row in r:
        a=row['amount_cents'];name=row['item']
        if None in row or a is None or name is None or not name.strip() or len(name)>100 or re.fullmatch(r'-?[0-9]{1,9}',a) is None:raise ValueError('row')
        out.append([name.strip(),int(a)])
        if len(out)>2000:raise ValueError('limit')
    return out

def stats(v,sales):
    n=0;unique=set();value=0
    for x in v:
        n+=1
        if sales:unique.add(x[0]);value+=x[1]
        else:unique.add(x);value=max(value,len(x))
    return {'Rows':n,'Total cents':value,'Unique items':len(unique)} if sales else {'Words':n,'Unique words':len(unique),'Longest word length':value}

def expected_html(title,v):
    chunks=['<!doctype html><html lang="en"><meta charset="utf-8"><title>',title,'</title><h1>',title,'</h1><table>']
    for k in sorted(v):chunks.extend(('<tr><th>',k,'</th><td>',str(v[k]),'</td></tr>'))
    chunks.append('</table></html>\n');return ''.join(chunks).encode()

def verify(t,b,deps):
    if t.id.startswith('rg_'):
        from .guardian.verify import verify as guardian_verify
        try:return guardian_verify(t.id,b,{k:a.data for k,a in deps.items()})
        except (ValueError,UnicodeError,KeyError,TypeError):return False
    try:
        d={k:a.data for k,a in deps.items()};i=t.id
        if i=='csv_clean':return json.loads(b)==parse_csv(d['csv'])
        if i=='text_clean':
            # Independent re-derivation: classify each code point, then match words over the class string.
            s=d['text'].decode('utf-8').casefold()
            cls=''.join('a' if c.isalnum() else 'm' if unicodedata.category(c).startswith('M') else 'j' if c in '\u200c\u200d' else '.' for c in s)
            found=[s[m.start():m.end()] for m in re.finditer(r'a(?:[am]|j(?=[am]))*',cls)]
            return json.loads(b)==found
        if i=='config_parse':return json.loads(b)==parse_config_bytes(d['config'])
        if i.startswith('config_'):
            if i=='config_render':v=json.loads(d['config_findings'])
            elif i in ('config_direct_audit','config_policy_eval'):v=evaluate_rules_independent(json.loads(d['config_entries']))
            else:return False
            return json.loads(b)==v if i=='config_policy_eval' else b==expected_html('Config audit report',v)
        sales=i.startswith('csv_');title='Sales report' if sales else 'Text report'
        if i.endswith('_render'):v=json.loads(d['sales_stats' if sales else 'text_stats'])
        elif i.endswith(('_direct','_summary')):v=stats(json.loads(d['rows' if sales else 'words']),sales)
        else:return False
        return json.loads(b)==v if i.endswith('_summary') else b==expected_html(title,v)
    except (ValueError,UnicodeError,KeyError,TypeError,csv.Error):return False
