"""Phase 6 assembly. Run state separate from shared recent telemetry."""
from .phase4 import engine as base_engine
from .recent_history import RecentStrategy
REVISION='phase6-independent-v1'
def engine(registry,store,history,*,adaptive=True,learn=True,fail=(),calls=None,timeout=5):
    e=base_engine(registry,store,fail,calls,timeout);e.revision=REVISION;e.strategy=RecentStrategy(history,adaptive=adaptive,learn=learn);return e
