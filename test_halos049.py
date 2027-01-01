"""Regression checks on the background after editable text has been moved."""
import sys
import unittest

sys.path.insert(0, ".upenv")
try:
    import cv2
    import numpy as np
    from mosaic033 import clean_halos
finally:
    sys.path.pop(0)


class HaloTests(unittest.TestCase):
    def setUp(self):
        self.box = (40, 40, 260, 80)
        self.mask = np.zeros((120, 300), np.uint8)
        cv2.putText(self.mask, "ABC", (55, 76), cv2.FONT_HERSHEY_SIMPLEX, 1.3, 255, 5)
        self.bg = np.full((120, 300, 3), (214, 225, 239), np.uint8)

    def test_shadow_beyond_crop_on_gradient(self):
        self.bg += (np.arange(300) // 20).astype(np.uint8)[None, :, None]
        original = self.bg.copy()
        shade = cv2.GaussianBlur(np.roll(self.mask, 5, axis=0), (7, 7), 1.4)
        shade[self.mask > 0] = 0
        self.bg -= (shade // 4)[:, :, None]
        before = cv2.absdiff(self.bg, original).sum()
        clean_halos(self.bg, self.mask, [self.box])
        self.assertLess(cv2.absdiff(self.bg, original).sum(), before * .3)
        self.assertLess(cv2.absdiff(self.bg, original)[80:83].max(), 12)

    def test_keep_border_and_disconnected_ornament(self):
        self.bg[81:83, :, :] = 30
        self.bg[51:55, 200:204] = 70
        expected = self.bg.copy()
        self.bg[77:81, 55:62] = 160
        clean_halos(self.bg, self.mask, [self.box])
        np.testing.assert_array_equal(self.bg[81:83], expected[81:83])
        np.testing.assert_array_equal(self.bg[:, 200:], expected[:, 200:])

    def test_skip_textured_art(self):
        bg = np.random.default_rng(8).integers(0, 256, self.bg.shape, dtype=np.uint8)
        original = bg.copy()
        clean_halos(bg, self.mask, [self.box])
        np.testing.assert_array_equal(bg, original)
