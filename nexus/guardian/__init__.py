"""LIVO Release Guardian: bounded, read-only, offline release-readiness analysis of a trusted project alias.

Nothing in this package executes, imports or installs code from the inspected project.
"""
ROOT_KINDS = ('rg_capture', 'rg_manifests', 'rg_licenses', 'rg_readmes', 'rg_texts', 'rg_tests', 'rg_configs')
FINDING_KINDS = ('rg_f_config', 'rg_f_deps', 'rg_f_license', 'rg_f_readme', 'rg_f_secrets', 'rg_f_tests')
GOAL = 'rg_report_html'
BRANCHES = ('deps', 'license', 'readme', 'secrets', 'tests', 'config')
STATUS_ORDER = {'FAIL': 0, 'UNKNOWN': 1, 'WARN': 2, 'PASS': 3}
VERIFIER_VERSION = 'guardian-verify-1'


def worst(statuses):
    statuses = list(statuses)
    return min(statuses, key=STATUS_ORDER.__getitem__) if statuses else 'UNKNOWN'
