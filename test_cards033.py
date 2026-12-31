"""Regression checks for grouped output and local paper repair."""
from io import BytesIO
import unittest

from PIL import Image
from pptx import Presentation

from app import object_summary


class GroupSummary(unittest.TestCase):
    def test_nested_card(self):
        deck = Presentation()
        shapes = deck.slides.add_slide(deck.slide_layouts[6]).shapes
        image = BytesIO()
        Image.new("RGB", (20, 20)).save(image, "PNG")
        picture = shapes.add_picture(image, 0, 0)
        label = shapes.add_textbox(0, 0, 10000, 10000)
        label.text = "A"
        shapes.add_group_shape([picture, label])
        data = BytesIO()
        deck.save(data)
        summary = object_summary(data.getvalue())
        self.assertEqual(summary["X-Text-Boxes"], "1")
        self.assertEqual(summary["X-Pictures"], "1")
        self.assertEqual(summary["X-No-Picture-Pages"], "")

    def test_paper_guard(self):
        import sys
        sys.path.insert(0, ".upenv")
        try:
            from cards033 import restore_paper
            import numpy as np
        finally:
            sys.path.pop(0)
        mask = np.zeros((60,60), np.uint8)
        mask[15:45,15:45] = 255
        for color, expected in ((249,249),(110,0)):
            src = np.full((60,60,3),color,np.uint8)
            dst = np.zeros_like(src)
            restore_paper(src,dst,(15,15,45,45),mask)
            self.assertEqual(int(dst[20,20,0]),expected)
            self.assertFalse(dst[0,0].any())
