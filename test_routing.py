"""Regression checks for the locally deployed conversion pipeline."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pymupdf
from fastapi import UploadFile

from app import export
from benchmark import fixtures, inspect


class RoutingTests(unittest.TestCase):
    def test_native_scan_and_mixed(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixtures(root)
            with pymupdf.open() as mixed:
                for name in ("native", "scan"):
                    with pymupdf.open(root / f"pair-{name}.pdf") as doc:
                        mixed.insert_pdf(doc)
                mixed.save(root / "pair-mixed.pdf")
            for mode in ("native", "scan", "mixed"):
                with self.subTest(mode=mode):
                    pdf = (root / f"pair-{mode}.pdf").read_bytes()
                    result = export(UploadFile(BytesIO(pdf)))
                    engine = "native" if mode == "native" else "pdf2ppt"
                    self.assertEqual(result.headers["X-Engine"], engine)
                    output = root / "result.pptx"
                    output.write_bytes(result.body)
                    pages = inspect(output)
                    self.assertEqual(len(pages), 2 if mode == "mixed" else 1)
                    for page in pages:
                        self.assertEqual(page["matched_titles"], 2)
                        self.assertEqual(page["matched_bounds_5pt"], 2)
                        for bg in page["backgrounds"]:
                            self.assertLess(max(bg["nonwhite"].values()), 0.01)

    def test_wide_scan_and_blank(self):
        from pptx import Presentation
        with TemporaryDirectory() as tmp:
            fixtures(Path(tmp))
            with pymupdf.open(Path(tmp) / "pair-scan.pdf") as original, pymupdf.open() as doc:
                page = doc.new_page(width=1440, height=810)
                page.show_pdf_page(page.rect, original, 0)
                doc.new_page(width=1440, height=810)
                result = export(UploadFile(BytesIO(doc.tobytes())))
            deck = Presentation(BytesIO(result.body))
            self.assertEqual(len(deck.slides), 2)
            self.assertEqual(result.headers["X-Pages"], "2")
            self.assertEqual(result.headers["X-No-Picture-Pages"], "2")
            self.assertTrue(any("季度" in s.text for s in deck.slides[0].shapes if s.has_text_frame))
            self.assertEqual(len(deck.slides[1].shapes), 1)
