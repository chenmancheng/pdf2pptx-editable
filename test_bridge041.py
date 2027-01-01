"""Check that moving an illustration leaves the crossing line on the paper."""
import sys
import unittest

sys.path.insert(0, ".upenv")
try:
    import numpy as np
    from repair032 import cut_paper_object
finally:
    sys.path.pop(0)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.image = np.full((200, 350, 3), 253, np.uint8)
        self.image[109:112, :] = (227, 200, 181)
        self.image[50:145, 130:190] = 33
        self.mask = np.zeros(self.image.shape[:2], np.uint8)
        self.rect = (80, 20, 240, 175)

    def cut(self):
        return cut_paper_object(self.image, self.rect, self.mask, self.mask)

    def test_continuous_paper_rule(self):
        rgba, paper, (x, y, r, b) = self.cut()
        self.assertTrue(np.all(paper[110-y, :, 2] == 181))
        self.assertEqual(rgba[110-y, 140-x, 3], 255)
        self.assertEqual(rgba[110-y, 90-x, 3], 0)

    def test_protected_area_and_unmatched_lines(self):
        self.mask[55, 140] = 255
        self.assertIsNone(self.cut())
        self.mask.fill(0)
        self.image[:, 240:] = 253
        self.assertIsNone(self.cut())
