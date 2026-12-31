"""Exercise asymmetric editing room on synthetic OCR text boxes."""
import unittest

from pptx import Presentation
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Pt

from edit_room import reserve


class EditingRoomTests(unittest.TestCase):
    def setUp(self):
        self.deck = Presentation()
        self.deck.slide_width = Pt(960)
        self.deck.slide_height = Pt(540)
        self.slide = self.deck.slides.add_slide(self.deck.slide_layouts[6])

    def add(self, text, x, y, w, h, size):
        box = self.slide.shapes.add_textbox(Pt(x), Pt(y), Pt(w), Pt(h))
        frame = box.text_frame
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        para = frame.paragraphs[0]
        para.alignment = PP_ALIGN.CENTER
        run = para.add_run()
        run.text = text
        run.font.size = Pt(size)
        return box

    def apply(self):
        reserve(self.slide, self.deck.slide_width, self.deck.slide_height)

    def test_left_edge_heading_grows_to_right(self):
        box = self.add("成长主题班会总结", 6, 30, 230, 35, 28)
        self.apply()
        self.assertEqual(box.text_frame.paragraphs[0].alignment, PP_ALIGN.LEFT)
        self.assertGreaterEqual(box.width, Pt(28 * 12))
        self.assertEqual(box.left, Pt(9))
        self.assertLessEqual(box.left + box.width, self.deck.slide_width)

    def test_neighbour_prevents_heading_growth(self):
        box = self.add("成长主题班会总结", 6, 30, 230, 35, 28)
        neighbour = self.add("注", 265, 30, 40, 35, 18)
        self.apply()
        self.assertLessEqual(box.left + box.width + Pt(3), neighbour.left)
        self.assertEqual(box.text_frame.paragraphs[0].alignment, PP_ALIGN.CENTER)

    def test_body_grows_up_only_into_empty_space(self):
        box = self.add("今天我们一起来看看新的课程安排", 180, 200, 410, 26, 20)
        below = self.add("注", 200, 229, 50, 25, 15)
        self.apply()
        self.assertEqual(box.text_frame.vertical_anchor, MSO_ANCHOR.BOTTOM)
        self.assertGreaterEqual(box.height, Pt(50))
        self.assertLessEqual(box.top + box.height, below.top)
