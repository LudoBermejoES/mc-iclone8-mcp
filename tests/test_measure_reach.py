"""Contact statistics of measure_reach (pure Python, RLPy mocked)."""
import math
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.modules.setdefault("RLPy", mock.MagicMock(name="RLPy"))
from tools.body import reach_stats  # noqa: E402

HALF = math.sqrt(0.5)
NONE, TURN_Z = (0, 0, 0, 1), (0, 0, HALF, HALF)  # no rotation; 90 degrees about Z


class TestReachStats(unittest.TestCase):
    def test_hand_that_travels_and_turns_with_the_object_does_not_slip(self):
        out = reach_stats([(0, (10, 0, 0), (0, 0, 0), NONE), (1, (50, 10, 0), (50, 0, 0), TURN_Z)])
        self.assertEqual((out["max_slip_cm"], out["min_cm"], out["max_cm"]), (0, 10, 10))

    def test_object_turning_under_a_still_hand_slips_at_equal_distance(self):
        out = reach_stats([(0, (10, 0, 0), (0, 0, 0), NONE), (7, (10, 0, 0), (0, 0, 0), TURN_Z)])
        self.assertEqual((out["max_cm"], out["max_slip_cm"], out["worst_frame"]), (10, 14.14, 7))


if __name__ == "__main__":
    unittest.main()
