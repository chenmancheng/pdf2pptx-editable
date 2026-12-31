"""Audit editability of generated decks. Full-slide pictures are backgrounds."""
import csv
import sys
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE


def audit(folder):
    with (folder / "audit.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["文件", "页码", "文本框", "非整页图片", "底图", "文字预览"])
        for path in sorted(folder.glob("*.pptx")):
            deck = Presentation(path)
            missing, flat, total, images = [], [], 0, 0
            for i, slide in enumerate(deck.slides, 1):
                text = [s.text for s in slide.shapes if s.has_text_frame and s.text.strip()]
                pics = [s for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE]
                bg = sum(s.width >= deck.slide_width * .95 and s.height >= deck.slide_height * .95 for s in pics)
                count = len(pics) - bg
                if not text:
                    missing.append(i)
                if not count:
                    flat.append(i)
                total += len(text)
                images += count
                preview = " / ".join(text)
                if preview.startswith(("=", "+", "-", "@")):
                    preview = "'" + preview
                writer.writerow([path.name, i, len(text), count, bg, preview])
            print(path.stem, len(deck.slides), total, images, "no text", missing, "no image", flat)


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
