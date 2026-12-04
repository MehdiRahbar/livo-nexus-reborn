"""Canonical JSON encoding shared by Guardian contracts (byte-stable across providers and platforms)."""
import json


def dumps(v):
    return json.dumps(v, ensure_ascii=True, separators=(',', ':'), sort_keys=True).encode()


def loads(b):
    def no_dup(pairs):
        d = {}
        for k, v in pairs:
            if k in d:
                raise ValueError('duplicate key in canonical document')
            d[k] = v
        return d
    return json.loads(b, object_pairs_hook=no_dup)
