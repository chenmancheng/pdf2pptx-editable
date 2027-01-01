"""Regression checks for background and label clearance."""
from io import BytesIO
import unittest

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.enum.text import PP_ALIGN
from pptx.util import Pt

from edit_room import protect_titles


class TitleClearanceTests(unittest.TestCase):
    def setUp(self):
        self.deck = Presentation()
        self.deck.slide_width = Pt(960)
        self.deck.slide_height = Pt(540)
        self.slide = self.deck.slides.add_slide(self.deck.slide_layouts[6])

    def add_box(self, x, w, alignment=PP_ALIGN.CENTER):
        box = self.slide.shapes.add_textbox(Pt(x), Pt(30), Pt(w), Pt(60))
        para = box.text_frame.paragraphs[0]
        para.alignment = alignment
        run = para.add_run()
        run.text = "成长活动总结会"
        run.font.size = Pt(30)
        return box

    def apply(self):
        protect_titles(self.slide, self.deck.slide_width, self.deck.slide_height)

    def test_painted_border(self):
        im = Image.new("RGB", (960, 540), "white")
        ImageDraw.Draw(im).line((810, 0, 810, 100), fill="black", width=2)
        data = BytesIO()
        im.save(data, "PNG")
        self.slide.shapes.add_picture(data, 0, 0, Pt(960), Pt(540))
        box = self.add_box(100, 780, PP_ALIGN.LEFT)
        self.apply()
        self.assertLess(box.left + box.width, Pt(810))
        self.assertGreaterEqual(box.text_frame.paragraphs[0].runs[0].font.size, Pt(27))

    def test_adjacent_badge(self):
        box = self.add_box(35, 480)
        badge = self.add_box(518, 70)
        self.apply()
        self.assertGreaterEqual(badge.left - box.left - box.width, Pt(12))

    def test_busy_left_margin(self):
        self.add_box(0, 32)
        box = self.add_box(35, 480)
        self.add_box(518, 70)
        self.apply()
        self.assertEqual(box.left, Pt(35))
