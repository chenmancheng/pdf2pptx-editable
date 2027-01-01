import sys
import unittest

sys.path.insert(0, ".upenv")
try:
    import cv2
    import numpy as np
    from label_color import sample_label
finally:
    sys.path.pop(0)


class LabelColorTests(unittest.TestCase):
    def test_pale_text_with_bright_frame_and_dark_text_on_gold(self):
        for base, fg in [((52, 71, 199), (236, 248, 254)),
                         ((185, 136, 32), (245, 255, 252)),
                         ((67, 195, 245), (93, 47, 31))]:
            with self.subTest(base=base):
                img = np.full((90, 280, 3), (220, 241, 255), np.uint8)
                img[16:74, 10:270] = (85, 163, 229)
                img[19:71, 13:267] = base
                ref = img.copy()
                cv2.putText(img, "Text 4", (39, 60), 0, 1.35, fg, 2, cv2.LINE_AA)
                color, (x, y, mask, fill) = sample_label(img, (32, 15, 196, 75))
                np.testing.assert_allclose(color, fg, atol=2)
                h, w = mask.shape
                cv2.copyTo(fill, mask, img[y:y+h, x:x+w])
                self.assertLess(np.abs(img.astype(float)-ref).max(), 8)

    def test_thin_ink_on_gradient(self):
        img = np.full((80, 420, 3), (41, 82, 197), np.uint8)
        img += (np.arange(420) // 23).astype(np.uint8)[None, :, None]
        ref = img.copy()
        cv2.putText(img, "TEST", (48, 53), 0, 1, (255, 255, 255), 1)
        color, (x, y, mask, fill) = sample_label(img, (35, 24, 170, 62))
        self.assertEqual(tuple(color), (255, 255, 255))
        h, w = mask.shape
        cv2.copyTo(fill, mask, img[y:y+h, x:x+w])
        self.assertLessEqual(cv2.absdiff(img, ref).max(), 2)

    def test_reject_frame_without_glyphs(self):
        img = np.full((80, 240, 3), (45, 52, 195), np.uint8)
        img[50:] = (215, 230, 250)
        self.assertIsNone(sample_label(img, (20, 15, 220, 60)))
