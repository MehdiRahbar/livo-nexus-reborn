"""Adaptive phase-5 engine assembly; no implicit graph fallback."""
from .phase4 import engine as base_engine
from .evolution import History,Strategy
REVISION='phase5-independent-v1'

def engine(registry,store,history,*,adaptive=True,learn=True,fail=(),calls=None,timeout=5):
    e=base_engine(registry,store,fail,calls,timeout)
    e.revision=REVISION
    e.strategy=Strategy(history,adaptive=adaptive,learn=learn)
    return e

if __name__=="__main__":
    from .phase4 import main
    raise SystemExit(main(adaptive_runner=True))
