"""Office-independent preview checks for generated editable presentations."""
from io import BytesIO
import unittest

from PIL import Image
from pptx import Presentation
from pptx.util import Pt

from preview040 import PreviewDeck, preview


def deck_bytes():
    deck = Presentation()
    deck.slide_width = Pt(640)
    deck.slide_height = Pt(360)
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    stream = BytesIO()
    Image.new("RGB", (16, 16), "red").save(stream, "PNG")
    picture = slide.shapes.add_picture(stream, Pt(10), Pt(20), Pt(20), Pt(20))
    box = slide.shapes.add_textbox(Pt(40), Pt(20), Pt(100), Pt(40))
    run = box.text_frame.paragraphs[0].add_run()
    run.text = "A"
    run.font.size = Pt(16)
    group = slide.shapes.add_group_shape([picture, box])
    group.left, group.top = Pt(100), Pt(100)
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    box = slide.shapes.add_textbox(Pt(600), Pt(5), Pt(50), Pt(20))
    box.text = "Long title with a line break\nSecond line"
    deck.slides.add_slide(deck.slide_layouts[6])
    out = BytesIO()
    deck.save(out)
    return out.getvalue()


class PreviewTests(unittest.TestCase):
    def test_moved_group_position_and_repeated_render(self):
        deck = PreviewDeck(deck_bytes())
        self.assertEqual(len(deck), 3)
        raw, warnings = deck.render(1)
        self.assertEqual(warnings, [])
        self.assertEqual(deck.render(1)[0], raw)
        image = Image.open(BytesIO(raw))
        self.assertEqual(image.size, (1280, 720))
        self.assertEqual(image.getpixel((210, 210)), (255, 0, 0))
        self.assertEqual(image.getpixel((30, 50)), (255, 255, 255))
        self.assertLess(image.crop((255, 200, 455, 280)).convert("L").getextrema()[0], 255)

    def test_issues_and_page_validation(self):
        data = deck_bytes()
        _, warnings = preview(data, 2)
        self.assertTrue(any("超出文本框" in s for s in warnings))
        self.assertTrue(any("超出页面" in s for s in warnings))
        self.assertTrue(any("非整页图片" in s for s in warnings))
        self.assertTrue(any("可编辑文字" in s for s in preview(data, 3)[1]))
        deck = PreviewDeck(data)
        for invalid in (-1, 0, 4):
            with self.assertRaises(ValueError):
                deck.render(invalid)

    def test_vertical_characters_stay_in_column(self):
        deck = Presentation()
        deck.slide_width, deck.slide_height = Pt(640), Pt(360)
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        box = slide.shapes.add_textbox(Pt(100), Pt(50), Pt(40), Pt(120))
        frame = box.text_frame
        frame._txBody.bodyPr.set("vert", "eaVert")
        run = frame.paragraphs[0].add_run()
        run.text = "ABCD"
        run.font.size = Pt(16)
        buf = BytesIO()
        deck.save(buf)
        png, _ = preview(buf.getvalue(), 1)
        image = Image.open(BytesIO(png)).convert("L")
        for top in (100, 160, 220, 280):
            self.assertLess(image.crop((200, top, 280, top+60)).getextrema()[0], 180)
