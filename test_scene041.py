"""Synthetic sill tests independent of the original PDF."""
import sys
import unittest

sys.path.insert(0, ".upenv")
try:
    import cv2
    import numpy as np
    from scene041 import extract_scene_object
finally:
    sys.path.pop(0)


def illustration(rail=True):
    canvas = np.full((1013, 1800, 3), (211, 224, 236), np.uint8)
    if rail:
        cv2.line(canvas, (800, 731), (1470, 615), (70, 80, 93), 4)
    cv2.ellipse(canvas, (1130, 705), (200, 85), 0, 0, 360, (153, 176, 242), -1)
    cv2.ellipse(canvas, (1130, 705), (200, 85), 0, 0, 360, (60, 65, 80), 4)
    return canvas, np.zeros(canvas.shape[:2], np.uint8)


class SceneTests(unittest.TestCase):
    def test_object_and_background(self):
        source, mask = illustration()
        before = source.copy()
        clean, obj, (x, y, r, b) = extract_scene_object(source, mask)
        self.assertTrue(np.array_equal(source, before))
        self.assertTrue(np.array_equal(clean[:500], source[:500]))
        self.assertEqual(obj[0, 0, 3], 0)
        self.assertEqual(obj[705-y, 1130-x, 3], 255)
        self.assertTrue(np.array_equal(obj[:, :, :3], source[y:b, x:r]))
        self.assertGreater(int(clean[705, 1130, 0]), 180)

    def test_no_rail_or_text_overlap(self):
        self.assertIsNone(extract_scene_object(*illustration(False)))
        source, mask = illustration()
        mask[700, 1130] = 255
        self.assertIsNone(extract_scene_object(source, mask))
