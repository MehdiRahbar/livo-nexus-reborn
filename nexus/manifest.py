"""Trusted provider manifest (contract `r3-contract-1`).

The manifest is the only source of *runnable* providers. Relate decides which of them are present,
enabled and how much they cost; the manifest decides which graph nodes may ever execute.
"""
import json
import re
from pathlib import Path

from .contracts import Tool

_PATH = Path(__file__).with_name('providers.manifest.json')
_ID = re.compile(r'^[a-z][a-z0-9_]{1,47}$')
_VER = re.compile(r'^\d+\.\d+\.\d+$')
MISSIONS_KNOWN = ('csv', 'text', 'config', 'guardian')


def _load():
    data = json.loads(_PATH.read_text(encoding='utf-8'))
    if data.get('manifest_version') != 1 or not isinstance(data.get('providers'), list):
        raise ValueError('unsupported provider manifest')
    seen = {}
    for p in data['providers']:
        if set(p) != {'id', 'version', 'requires', 'produces', 'cost', 'mission', 'install'}:
            raise ValueError('invalid manifest entry fields')
        if not _ID.fullmatch(p['id']) or not _VER.fullmatch(p['version']) or p['mission'] not in MISSIONS_KNOWN:
            raise ValueError('invalid manifest entry: ' + str(p.get('id')))
        if type(p['cost']) is not int or not 1 <= p['cost'] <= 100 or type(p['install']) is not bool:
            raise ValueError('invalid manifest cost/install: ' + p['id'])
        if p['id'] in seen:
            raise ValueError('duplicate manifest id: ' + p['id'])
        Tool(p['id'], tuple(sorted(p['requires'])), p['produces'], p['cost'])  # contract validation
        seen[p['id']] = p
    return data['contract_version'], seen


CONTRACT_VERSION, ENTRIES = _load()
VERSIONS = {k: v['version'] for k, v in ENTRIES.items()}


def tool(pid):
    e = ENTRIES[pid]
    return Tool(pid, tuple(sorted(e['requires'])), e['produces'], e['cost'])


def default_installed():
    return tuple(tool(k) for k, e in ENTRIES.items() if e['install'])


def available_not_installed():
    return tuple(tool(k) for k, e in ENTRIES.items() if not e['install'])


def version_key(pid, version=None):
    return f'{pid}@{version or VERSIONS[pid]}'


def mission_of(pid):
    return ENTRIES[pid]['mission'] if pid in ENTRIES else None
