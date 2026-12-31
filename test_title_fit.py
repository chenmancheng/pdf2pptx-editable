import unittest
from io import BytesIO
from zipfile import ZipFile

from pptx import Presentation
from pptx.util import Pt

from title_fit import repair


class TitleFitTests(unittest.TestCase):
    def sample(self, text, angle=0):
        deck = Presentation()
        for _ in range(2):
            slide = deck.slides.add_slide(deck.slide_layouts[6])
            box = slide.shapes.add_textbox(0, 0, Pt(200), Pt(50))
            box.rotation = angle
            run = box.text_frame.paragraphs[0].add_run()
            run.text = text
            run.font.name = "Microsoft YaHei"
            run.font.size = Pt(30)
        stream = BytesIO()
        deck.save(stream)
        return stream.getvalue()

    def test_only_requested_slide_changes(self):
        data = self.sample("这是一个很长的标题")
        result, count, review = repair(data, [1, 1])
        self.assertEqual((count, review), (1, []))
        with ZipFile(BytesIO(data)) as old, ZipFile(BytesIO(result)) as new:
            self.assertEqual([p for p in old.namelist() if old.read(p) != new.read(p)],
                             ["ppt/slides/slide1.xml"])
        self.assertEqual(repair(result, [1]), (result, 0, []))

    def test_preserve_small_or_rotated(self):
        for data in (self.sample("长标题" * 10), self.sample("旋转标题", 15)):
            self.assertEqual(repair(data, [1]), (data, 0, [1]))

    def test_invalid_page(self):
        with self.assertRaises(ValueError):
            repair(self.sample("正常标题"), [0])
