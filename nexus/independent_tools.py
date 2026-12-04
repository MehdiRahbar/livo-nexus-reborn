"""Phase 04+: independently implemented report routes for CSV, Text, and Config JSON. Trusted pure plugins."""
import json
from .contracts import Tool
from .file_tools import TOOLS as OLD, html as format_html, pack, run as old_run
from .config_audit import parse_config_bytes

TOOLS=tuple(t for t in OLD if t.id not in {'csv_direct','csv_summary'})+(
    Tool('csv_jinja_direct',('rows',),'sales_html'),
    Tool('csv_sqlite_summary',('rows',),'sales_stats',2),
    Tool('config_parse',('config',),'config_entries'),
    Tool('config_direct_audit',('config_entries',),'config_html'),
    Tool('config_policy_eval',('config_entries',),'config_findings',2),
    Tool('config_render',('config_findings',),'config_html',2),
)

def _audit_findings(cfg):
    checks=(
        bool(cfg['tls_enabled']),
        all(ep.startswith('https://') for ep in cfg['endpoints']),
        int(cfg['timeout_ms'])<=10000,
        int(cfg['max_retries'])<=3,
        ('*' not in cfg['allowed_tools']) and not (cfg['environment']=='production' and bool(cfg.get('debug',False))),
    )
    passed=sum(1 for ok in checks if ok)
    return {'Passed checks':passed,'Total checks':len(checks),'Warnings':len(checks)-passed}

from .manifest import ENTRIES as _MANIFEST, tool as _manifest_tool
# Release Guardian providers (trusted, implemented in nexus.guardian). Includes manifest entries that are
# available but not installed in the graph by default; availability in the graph is decided by Relate.
TOOLS=TOOLS+tuple(_manifest_tool(k) for k in _MANIFEST if k.startswith('rg_'))

def run(tool,d):
    if tool.startswith('rg_'):
        from .guardian.verify import run as guardian_run
        return guardian_run(tool,d)
    if tool=='csv_jinja_direct':
        from jinja2 import Environment, StrictUndefined
        rows=json.loads(d['rows'])
        totals={'Rows':len(rows),'Total cents':sum(r[1] for r in rows),'Unique items':len({r[0] for r in rows})}
        template='<!doctype html><html lang="en"><meta charset="utf-8"><title>Sales report</title><h1>Sales report</h1><table>{% for k,v in totals|dictsort %}<tr><th>{{ k }}</th><td>{{ v }}</td></tr>{% endfor %}</table></html>\n'
        return Environment(autoescape=True,undefined=StrictUndefined,keep_trailing_newline=True).from_string(template).render(totals=totals).encode()
    if tool=='csv_sqlite_summary':
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(':memory:')) as c, c:
            c.execute('CREATE TABLE sales(item TEXT NOT NULL, cents INTEGER NOT NULL)')
            c.executemany('INSERT INTO sales VALUES (?,?)',json.loads(d['rows']))
            n,total,unique=c.execute('SELECT count(*),coalesce(sum(cents),0),count(distinct item) FROM sales').fetchone()
        return pack({'Rows':n,'Total cents':total,'Unique items':unique})
    if tool=='config_parse':
        return pack(parse_config_bytes(d['config']))
    if tool=='config_direct_audit':
        from jinja2 import Environment, StrictUndefined
        cfg=json.loads(d['config_entries'])
        failed=0
        if not cfg['tls_enabled']:failed+=1
        for ep in cfg['endpoints']:
            if not ep.startswith('https://'):
                failed+=1
                break
        if cfg['timeout_ms']>10000:failed+=1
        if cfg['max_retries']>3:failed+=1
        if '*' in cfg['allowed_tools'] or (cfg['environment']=='production' and cfg.get('debug',False)):failed+=1
        totals={'Passed checks':5-failed,'Total checks':5,'Warnings':failed}
        template='<!doctype html><html lang="en"><meta charset="utf-8"><title>Config audit report</title><h1>Config audit report</h1><table>{% for k,v in totals|dictsort %}<tr><th>{{ k }}</th><td>{{ v }}</td></tr>{% endfor %}</table></html>\n'
        return Environment(autoescape=True,undefined=StrictUndefined,keep_trailing_newline=True).from_string(template).render(totals=totals).encode()
    if tool=='config_policy_eval':
        return pack(_audit_findings(json.loads(d['config_entries'])))
    if tool=='config_render':
        return format_html('Config audit report',json.loads(d['config_findings']))
    if tool not in {t.id for t in TOOLS}: raise ValueError('unknown tool')
    return old_run(tool,d)
