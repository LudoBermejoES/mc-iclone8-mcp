"""Plant detection and key planning of correct_foot_contacts (pure Python, RLPy mocked)."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.modules.setdefault("RLPy", mock.MagicMock(name="RLPy"))
from tools.foot_contacts import drift, find_plants, plan_keys  # noqa: E402


def walk(frames=60):
    """Foot planted at x=0 for 0-19, swings 20-29 (up to z 20), planted at x=50 for 30-49, swings 50-59."""
    out = []
    for f in range(frames):
        if f < 20:
            x, z = 0.0, 10.0
        elif f < 30:
            x, z = (f - 19) * 5.0, 10.0 + 20.0 * (1 - abs(f - 24.5) / 5.5)
        elif f < 50:
            x, z = 50.0 + 0.1 * (f - 30), 10.0  # slides 0.1 cm per frame
        else:
            x, z = 52.0 + (f - 49) * 5.0, 15.0
        out.append((f, x, 0.0, z))
    return out


class TestPlants(unittest.TestCase):
    def test_two_plants_found(self):
        self.assertEqual(find_plants(walk(), 0.6, 3.0, 6), [(0, 19), (31, 49)])

    def test_sliding_above_threshold_is_not_a_plant(self):
        self.assertEqual(find_plants(walk(), 0.05, 3.0, 6), [(0, 19)])

    def test_open_plant_at_range_end_is_kept(self):
        self.assertEqual(find_plants(walk()[:45], 0.6, 3.0, 6), [(0, 19), (31, 44)])

    def test_short_plant_dropped(self):
        self.assertEqual(find_plants(walk(), 0.6, 3.0, 25), [])

    def test_height_excludes_raised_still_foot(self):
        samples = [(f, 0.0, 0.0, 30.0 if f >= 10 else 10.0) for f in range(20)]
        self.assertEqual(find_plants(samples, 0.6, 3.0, 5), [(0, 9)])

    def test_plan_trims_and_skips_inverted(self):
        planned, skipped = plan_keys([(0, 19), (31, 40)], walk(), 4, -4, 6)
        self.assertEqual([(p["target_frame"], p["release_frame"]) for p in planned], [(4, 15)])
        self.assertEqual(skipped[0]["first"], 31)
        self.assertEqual(planned[0]["position"], {"x": 0.0, "y": 0.0, "z": 10.0})

    def test_plans_do_not_overlap(self):
        planned, _ = plan_keys(find_plants(walk(), 0.6, 3.0, 6), walk(), 0, 0, 6)
        for a, b in zip(planned, planned[1:]):
            self.assertLess(a["release_frame"], b["target_frame"])

    def test_drift(self):
        self.assertEqual(drift(walk(), 31, 49), (1.8, 1.8))


if __name__ == "__main__":
    unittest.main()
