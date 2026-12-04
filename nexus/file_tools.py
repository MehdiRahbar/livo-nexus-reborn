"""Pure, bounded file transformations. No third-party code or external effects."""
import csv, io, json, re, unicodedata
from collections import Counter
from .contracts import Tool

MAX_INPUT=128_000
MAX_OUTPUT=512_000
TOOLS=(Tool('csv_clean',('csv',),'rows'),Tool('csv_direct',('rows',),'sales_html'),Tool('csv_summary',('rows',),'sales_stats',2),Tool('csv_render',('sales_stats',),'sales_html',2),Tool('text_clean',('text',),'words'),Tool('text_direct',('words',),'text_html'),Tool('text_summary',('words',),'text_stats',2),Tool('text_render',('text_stats',),'text_html',2))

def pack(v): return json.dumps(v,ensure_ascii=True,separators=(',',':'),sort_keys=True).encode()
def rows(raw):
    if len(raw)>MAX_INPUT: raise ValueError('input limit')
    r=csv.reader(io.StringIO(raw.decode('utf-8-sig'),newline=''),strict=True)
    if next(r,None)!=['item','amount_cents']: raise ValueError('expected item,amount_cents')
    out=[]
    for row in r:
        if not row: continue  # blank line; csv.DictReader in the verifier skips these too
        if len(row)!=2 or not row[0].strip() or len(row[0])>100 or not re.fullmatch(r'-?[0-9]{1,9}',row[1]): raise ValueError('invalid row')
        out.append([row[0].strip(),int(row[1])])
        if len(out)>2000: raise ValueError('row limit')
    return out

_JOINERS=frozenset('\u200c\u200d')  # ZWNJ / ZWJ, used inside words in e.g. Persian and Indic scripts
def tokenize(text):
    """Words start with an alphanumeric code point and continue over alphanumerics and combining
    marks (Unicode category M*). A single ZWNJ/ZWJ stays inside a word only when more letters follow."""
    out=[];cur=[];joiner=''
    for c in text:
        if c.isalnum() or (cur and unicodedata.category(c)[0]=='M'):
            if joiner: cur.append(joiner);joiner=''
            cur.append(c)
        elif cur and c in _JOINERS and not joiner: joiner=c
        else:
            if cur: out.append(''.join(cur))
            cur=[];joiner=''
    if cur: out.append(''.join(cur))
    return out
def words(raw):
    if len(raw)>MAX_INPUT: raise ValueError('input limit')
    out=tokenize(raw.decode('utf-8').casefold())
    if len(out)>16000 or any(len(x)>128 for x in out): raise ValueError('word limit')
    return out

def sales(v): return {'Rows':len(v),'Total cents':sum(x[1] for x in v),'Unique items':len({x[0] for x in v})}
def text(v): return {'Words':len(v),'Unique words':len(Counter(v)),'Longest word length':max(map(len,v),default=0)}
def html(title,v):
    body=''.join(f'<tr><th>{k}</th><td>{v[k]}</td></tr>' for k in sorted(v))
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><title>'+title+'</title><h1>'+title+'</h1><table>'+body+'</table></html>\n').encode()

def run(tool,d):
    if tool=='csv_clean':return pack(rows(d['csv']))
    if tool=='text_clean':return pack(words(d['text']))
    if tool=='csv_summary':return pack(sales(json.loads(d['rows'])))
    if tool=='text_summary':return pack(text(json.loads(d['words'])))
    if tool=='csv_direct':return html('Sales report',sales(json.loads(d['rows'])))
    if tool=='text_direct':return html('Text report',text(json.loads(d['words'])))
    if tool=='csv_render':return html('Sales report',json.loads(d['sales_stats']))
    if tool=='text_render':return html('Text report',json.loads(d['text_stats']))
    raise ValueError('unknown tool')
