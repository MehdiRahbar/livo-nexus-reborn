from dataclasses import dataclass
from typing import Protocol

@dataclass(frozen=True, slots=True)
class Tool:
    id: str
    needs: tuple[str, ...]
    gives: str
    cost: int = 1
    def __post_init__(self):
        if not self.id or not self.gives or self.cost <= 0 or len(set(self.needs)) != len(self.needs) or self.gives in self.needs:
            raise ValueError('invalid monotonic pure capability contract')

class Registry(Protocol):
    def tools(self) -> tuple[Tool, ...]: ...

@dataclass(frozen=True, slots=True)
class FixtureRegistry:
    """TEST ONLY; not Relate and never a production fallback."""
    entries: tuple[Tool, ...]
    def tools(self): return self.entries
