"""Baseline INS: the 20 synthetic scenarios with known truth, one test each (simulation; see synthetic_suite.py).

The trajectory generators (analysis/synthetic_motion.py) share no code with the navigator, and the truth is used only
for the comparison after navigation.
"""
import unittest

import tests.helpers  # noqa: F401
from analysis.navigation_evaluation import synthetic_suite


def _make(fn):
    def test(self):
        result = fn()
        if result.skipped:
            self.skipTest(result.skipped)
        failed = [c.as_dict() for c in result.checks if not c.ok]
        self.assertFalse(failed, f"{result.name}: {failed}")
        self.assertTrue(result.checks)
    test.__doc__ = fn.__name__ + ": " + (fn.__doc__ or "").strip().split("\n")[0]
    return test


class SyntheticScenarios(unittest.TestCase):
    pass


for _fn in synthetic_suite.SCENARIOS:
    setattr(SyntheticScenarios, "test_" + _fn.__name__, _make(_fn))


class SyntheticIndependence(unittest.TestCase):
    def test_generator_does_not_import_the_navigator(self):
        import ast
        from pathlib import Path
        src = Path(synthetic_suite.sm.__file__).read_text(encoding="utf-8")
        imported = {n.module for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom) and n.module}
        imported |= {a.name for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Import) for a in n.names}
        self.assertFalse([m for m in imported if m.startswith("algorithms")], imported)

    def test_specific_force_contains_gravity(self):
        run = synthetic_suite.sm.sample(synthetic_suite.sm.EulerTrajectory(1.0), prefix_s=0.0)
        self.assertAlmostEqual(run.f_body[0][2], synthetic_suite.sm.G, places=12)


if __name__ == "__main__":
    unittest.main()
