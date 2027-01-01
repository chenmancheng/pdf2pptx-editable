import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / ".upenv"))
try:
    import numpy as np
    from vertical_ink import column, restore_grain
finally:
    sys.path.pop(0)


class ColumnTests(unittest.TestCase):
    def test_vertical_only(self):
        crop = np.full((200, 50, 3), (80, 120, 160), np.uint8)
        for y in range(0, 200, 50):
            crop[y+5:y+45, 20:32] = (80, 40, 20)
        ink, color = column(crop, "生活经验")
        self.assertTrue(ink[20, 24])
        self.assertFalse(ink[20, 0])
        self.assertIsNone(column(crop.transpose(1, 0, 2), "生活经验"))
        crop[:50] = (80, 120, 160)
        self.assertIsNone(column(crop, "生活经验"))

    def test_grain_is_repeatable(self):
        source = np.random.default_rng(1).integers(90, 102, (80, 50, 3), dtype=np.uint8)
        mask = np.zeros((80, 50), np.uint8)
        mask[10:70, 15:35] = 255
        fixed = np.full_like(source, 96)
        out = restore_grain(source, fixed, mask)
        self.assertGreater(out[mask > 0].std(), 0)
        np.testing.assert_array_equal(out, restore_grain(source, fixed, mask))
