"""Run unittest normally or use python test_converter.py --examples for fixtures."""

import sys
import unittest
from io import BytesIO
from pathlib import Path

import pymupdf
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE


def sample_pdf(scanned=False):
    """Render a small illustration separately so the PDF contains a real image."""
    with pymupdf.open() as illustration:
        tile = illustration.new_page(width=240, height=180)
        tile.draw_rect(tile.rect, fill=(0.89, 0.95, 1), color=None)
        for i, height in enumerate((40, 90, 65, 125)):
            x = 30 + 48 * i
            tile.draw_rect(
                pymupdf.Rect(x, 150 - height, x + 32, 150),
                color=None, fill=(0.12, 0.38, 0.84),
            )
        image = tile.get_pixmap().tobytes("png")

    with pymupdf.open() as native:
        page = native.new_page(width=720, height=405)
        page.insert_text((52, 145), "季度报告", fontname="china-s", fontsize=38)
        page.insert_text((52, 198), "Quarterly report", fontsize=22)
        page.insert_image(pymupdf.Rect(400, 106, 640, 286), stream=image)
        if not scanned:
            return native.tobytes()
        with pymupdf.open() as raster:
            flat = raster.new_page(width=720, height=405)
            flat.insert_image(flat.rect, stream=page.get_pixmap().tobytes("png"))
            return raster.tobytes()


class ConverterTests(unittest.TestCase):
    def test_editable_objects(self):
        from converter import convert

        result = convert(sample_pdf())
        self.assertIsInstance(result, bytes)
        deck = Presentation(BytesIO(result))
        self.assertEqual(len(deck.slides), 1)
        shapes = deck.slides[0].shapes
        text = "".join(s.text for s in shapes if s.has_text_frame)
        self.assertIn("季度报告", text)
        self.assertIn("Quarterly report", text)
        pictures = [s for s in shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE]
        self.assertEqual(len(pictures), 1)
        self.assertAlmostEqual(pictures[0].left / deck.slide_width, 400 / 720, delta=0.01)
        self.assertAlmostEqual(pictures[0].width / deck.slide_width, 240 / 720, delta=0.01)

    def test_scanned_page_rejected(self):
        from converter import convert

        with self.assertRaises(ValueError):
            convert(sample_pdf(scanned=True))


if __name__ == "__main__":
    if sys.argv[1:] == ["--examples"]:
        output = Path(__file__).parent / "examples"
        output.mkdir(exist_ok=True)
        (output / "native.pdf").write_bytes(sample_pdf())
        (output / "scanned.pdf").write_bytes(sample_pdf(scanned=True))
    else:
        unittest.main()
