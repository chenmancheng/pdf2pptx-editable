import unittest
from io import BytesIO

import sys

sys.path.insert(0, '.upenv')
try:
    import cv2
    import numpy as np
finally:
    sys.path.pop(0)
from PIL import Image
from pptx import Presentation

from illustrated import detail_layer, picture
from preview040 import preview


class DetailTests(unittest.TestCase):
    def test_keep_original_texture_and_repaired_area(self):
        source = np.random.default_rng(1).integers(0, 256, (80, 120, 3), dtype=np.uint8)
        analysis = cv2.resize(source, (60, 40))
        layer = analysis[5:35, 10:40].copy()
        layer[10:20, 10:20] = 255
        rgba = cv2.cvtColor(layer, cv2.COLOR_BGR2BGRA)
        rgba[:3, :, 3] = 0
        result = detail_layer(source, analysis, rgba, 10, 5)
        self.assertEqual(result.shape, (60, 60, 4))
        np.testing.assert_array_equal(result[8:18, :, :3], source[18:28, 20:80])
        self.assertTrue((result[25:35, 25:35] == 255).all())
        self.assertFalse(result[:5, :, 3].any())
        restored = cv2.imdecode(np.frombuffer(picture(result).getvalue(), np.uint8), -1)
        np.testing.assert_array_equal(result, restored)

    def test_full_page_preview_keeps_native_detail(self):
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        bg = picture(np.zeros((1536, 2048, 3), np.uint8))
        slide.shapes.add_picture(bg, 0, 0, deck.slide_width, deck.slide_height)
        data = BytesIO()
        deck.save(data)
        png, _ = preview(data.getvalue(), 1)
        self.assertEqual(Image.open(BytesIO(png)).size, (2048, 1536))
