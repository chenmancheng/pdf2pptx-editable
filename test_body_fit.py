"""Regression checks for opt-in body, multiline and tilted text fitting."""
import unittest
from io import BytesIO

from pptx import Presentation
from pptx.util import Pt

from title_fit import repair


def sample():
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    group = slide.shapes.add_group_shape()
    for index, lines in enumerate([
        ["互动思考家园"],
        ["第一行正文", "第二行正文"],
        ["正文内容要适当缩小"],
        ["保持短标签不变"],
    ]):
        shapes = group.shapes if index == 2 else slide.shapes
        width = 400 if index == 3 else 180
        box = shapes.add_textbox(Pt(20), Pt(60 * index), Pt(width), Pt(55))
        box.rotation = 352 if index == 0 else 0
        frame = box.text_frame
        for i, text in enumerate(lines):
            para = frame.add_paragraph() if i else frame.paragraphs[0]
            run = para.add_run()
            run.text = text
            run.font.name = "Microsoft YaHei"
            run.font.size = Pt(30)
    stream = BytesIO()
    deck.save(stream)
    return stream.getvalue()


class ExtendedFitTests(unittest.TestCase):
    def test_geometry_content_and_count(self):
        original = sample()
        result, count, review = repair(original, [1], scope="all")
        self.assertEqual((count, review), (3, []))

        def snapshot(data):
            shapes = Presentation(BytesIO(data)).slides[0].shapes
            boxes = [shapes[0].shapes[0], shapes[1], shapes[2], shapes[3]]
            return [(s.text, s.rotation, s.left, s.top, s.width, s.height,
                     [r.font.size.pt for p in s.text_frame.paragraphs for r in p.runs])
                    for s in boxes]

        before, after = snapshot(original), snapshot(result)
        for old, new in zip(before[:3], after[:3]):
            self.assertEqual(old[:-1], new[:-1])
            self.assertTrue(all(14 <= size < 30 for size in new[-1]))
        self.assertEqual(before[-1], after[-1])
        self.assertEqual(repair(result, [1], scope="all"), (result, 0, []))

    def test_reject_unknown_scope(self):
        with self.assertRaises(ValueError):
            repair(sample(), [1], "unknown")

    def test_two_lines_keep_lower_edge_and_respect_neighbour(self):
        for blocked in (False, True):
            deck = Presentation(BytesIO(sample()))
            slide = deck.slides[0]
            box = slide.shapes[2]
            box.left = Pt(400)
            box.height = Pt(30)
            box.text_frame.margin_top = box.text_frame.margin_bottom = 0
            if blocked:
                slide.shapes.add_textbox(Pt(400), box.top - Pt(20), Pt(180), Pt(19))
            original = BytesIO()
            deck.save(original)
            result, _, review = repair(original.getvalue(), [1], "all")
            fixed = Presentation(BytesIO(result)).slides[0].shapes[2]
            self.assertEqual(fixed.top + fixed.height, box.top + box.height)
            self.assertEqual(fixed.height == box.height, blocked)
            self.assertEqual(review, [1] if blocked else [])
