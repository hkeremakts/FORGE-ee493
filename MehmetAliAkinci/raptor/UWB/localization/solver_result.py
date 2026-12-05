"""Result record shared by all position solvers (metres)."""
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class SolverResult:
    ok: bool
    x: Optional[float] = None
    y: Optional[float] = None
    converged: bool = False
    iterations: int = 0
    message: str = ''
    weights: Optional[List[float]] = None  # robust solver: final per-anchor IRLS weights
