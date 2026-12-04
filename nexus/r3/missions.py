"""Mission catalog and server-configured Release Guardian project aliases.

Aliases are fixed when the server starts. Neither the browser nor an MCP agent can supply a path.
Built-in aliases:
* `acme-billing` : bundled synthetic Python service with known release defects (safe to edit; it is a demo).
* `livo-self`    : this LIVO Nexus Reborn source tree (bundled demo projects excluded).
"""
from pathlib import Path

from ..guardian.capture import CaptureError, validate_project

REPO = Path(__file__).resolve().parents[2]
SAMPLES = REPO / 'samples' / 'guardian'

MISSION_META = [
    {'id': 'guardian', 'title': 'Release Guardian', 'tagline': 'Is this project ready to ship?', 'input': 'project',
     'description': 'Six independent checks (dependencies, license and notices, README and AI disclosure, secret patterns, test evidence, deployment config) fan into one verified readiness report.'},
    {'id': 'csv', 'title': 'Sales CSV summary', 'tagline': 'Verified totals from a CSV', 'input': 'text',
     'description': 'Validates item,amount_cents rows and produces a verified sales report.'},
    {'id': 'text', 'title': 'Text metrics', 'tagline': 'Unicode-aware word metrics', 'input': 'text',
     'description': 'Counts words, unique words and longest word with a verified report.'},
    {'id': 'config', 'title': 'Config audit', 'tagline': 'Deployment policy check', 'input': 'text',
     'description': 'Checks one deployment JSON against five policy rules.'},
]


def default_projects():
    out = {}
    for alias, path, exclude, label in (
            ('acme-billing', SAMPLES / 'acme-billing', (), 'Acme Billing (bundled demo service)'),
            ('livo-self', REPO, ('samples/guardian', 'native-workspace', 'workspace'), 'LIVO Nexus Reborn (this repository)')):
        try:
            if path.is_dir():
                out[alias] = validate_project(alias, path, exclude, label)
        except CaptureError:
            continue
    return out


def mission_list(studio):
    projects = [{'alias': p.alias, 'label': p.label} for p in sorted(studio.projects.values(), key=lambda p: p.alias)]
    out = []
    for m in MISSION_META:
        if m['id'] == 'guardian' and studio.mode != 'relate':
            continue
        out.append(dict(m, projects=projects if m['id'] == 'guardian' else []))
    return out


MISSION_ROOTS = {'csv': ('csv',), 'text': ('text',), 'config': ('config',)}


def mission_goal(mission):
    from ..file_workflow import KINDS
    from ..guardian import GOAL, ROOT_KINDS
    if mission == 'guardian':
        return GOAL, tuple(ROOT_KINDS)
    root, goal = KINDS[mission]
    return goal, (root,)
