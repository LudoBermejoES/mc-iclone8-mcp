"""Key planning of edit_motion_layer (pure Python, RLPy mocked)."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.modules.setdefault("RLPy", mock.MagicMock(name="RLPy"))
from tools.animation import plan_layer_keys  # noqa: E402

RX, RY, RZ = "Rotation/RotationX", "Rotation/RotationY", "Rotation/RotationZ"


class PlanLayerKeys(unittest.TestCase):
    def test_anchor_and_offset_keys_all_rotation_axes(self):
        plan, over = plan_layer_keys([30, {"frame": 60, "rotation_degrees": {"x": 20}}], "replace", lambda c, f: 5.0, {})
        self.assertEqual(plan, {30: {RX: 0.0, RY: 0.0, RZ: 0.0}, 60: {RX: 20.0, RY: 0.0, RZ: 0.0}})
        self.assertEqual(over, [])

    def test_add_stacks_on_current_layer(self):
        plan, _ = plan_layer_keys([{"frame": 60, "rotation_degrees": {"z": -10}}], "add", lambda c, f: 4.0 if c == RZ else 0.0, {})
        self.assertEqual(plan[60][RZ], -6.0)

    def test_translation_only_when_asked_and_overwrites_reported(self):
        plan, over = plan_layer_keys([{"frame": 10, "translation": {"x": 3}}, 20], "add", lambda c, f: 0.0, {RX: {20}})
        self.assertEqual(plan[20]["Position/PositionX"], 0.0)
        self.assertEqual(plan[10]["Position/PositionX"], 3.0)
        self.assertEqual(over, [(20, RX)])

    def test_refusals(self):
        for frames, mode in (([], "add"), ([5, 5], "add"), ([-1], "add"), ([5], "blend")):
            with self.assertRaises(ValueError):
                plan_layer_keys(frames, mode, lambda c, f: 0.0, {})


if __name__ == "__main__":
    unittest.main()
