"""Native vector and small illustrated deck checks with generated fixtures."""
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf
from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from converter import convert
from upstream import scan_only_pages


class NativeTests(unittest.TestCase):
    def test_retain_lines_without_duplicate_photo_or_text(self):
        stream = BytesIO()
        Image.new("RGB", (60, 60), "red").save(stream, "PNG")
        with pymupdf.open() as doc:
            page = doc.new_page(width=600,height=400)
            for y in range(100, 200, 25):
                page.draw_line((10,y),(590,y),color=(0,0,0),width=3)
            page.insert_image((40,220,160,340),stream=stream.getvalue())
            page.insert_text((30,70),"Test",fontsize=36)
            data = doc.tobytes()
        new = Presentation(BytesIO(convert(data, editing=True))).slides[0]
        old = Presentation(BytesIO(convert(data))).slides[0]
        self.assertEqual(len(old.shapes),2)
        self.assertEqual(len(new.shapes),3)
        self.assertEqual(new.shapes[2].text,"Test")
        self.assertGreater(new.shapes[2].width,old.shapes[1].width)
        self.assertEqual(new.shapes[1].shape_type,MSO_SHAPE_TYPE.PICTURE)
        bg = Image.open(BytesIO(new.shapes[0].image.blob))
        self.assertEqual(bg.size, (2400, 1600))
        self.assertEqual(bg.crop((0,0,800,313)).getextrema()[0],(255,255))
        self.assertLess(bg.getpixel((132,400))[0],10)
        self.assertEqual(bg.getpixel((332,1068)),(255,255,255))

    def test_compact_processing_requires_full_scan_and_opt_in(self):
        with TemporaryDirectory() as folder, pymupdf.open() as doc:
            source = Path(folder)/"fixture.pdf"
            page = doc.new_page(width=600,height=400)
            page.insert_image(page.rect, stream=page.get_pixmap().tobytes("png"))
            source.write_bytes(doc.tobytes())
            self.assertIsNone(scan_only_pages(source))
            self.assertIsNotNone(scan_only_pages(source, True))
            page.insert_text((10,20),"Has text")
            source.write_bytes(doc.tobytes())
            self.assertIsNone(scan_only_pages(source, True))
