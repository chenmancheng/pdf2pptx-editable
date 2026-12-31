"""Generate equivalent PDF fixtures or inspect PPTX objects on a 720 x 405 grid."""
import argparse
from io import BytesIO
import json
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

W, H = 720, 405
BOXES = [(48, 132, 336, 348), (384, 132, 672, 348)]
TITLES = ["季度销售报告", "Quarterly sales report"]


def fixtures(directory):
    directory.mkdir(parents=True, exist_ok=True)
    with pymupdf.open() as doc:
        page = doc.new_page(width=W, height=H)
        page.insert_text((48, 55), TITLES[0], fontname="china-s", fontsize=32)
        page.insert_text((48, 94), TITLES[1], fontsize=24)
        for i, box in enumerate(BOXES):
            image = Image.new("RGB", (576, 432), ["#d4e5ff", "#ffdbac"][i])
            draw = ImageDraw.Draw(image)
            if i == 0:
                for j, height in enumerate([120, 240, 170, 310]):
                    x = 60 + j * 120
                    draw.rectangle((x, 372 - height, x + 85, 372), "#2255bd")
            else:
                draw.ellipse((124, 52, 452, 380), "#ff7744")
                draw.pieslice((124, 52, 452, 380), 270, 360, "#992d21")
                draw.ellipse((202, 130, 374, 302), "#ffdbac")
            stream = BytesIO()
            image.save(stream, format="PNG")
            page.insert_image(pymupdf.Rect(*box), stream=stream.getvalue())
        (directory / "pair-native.pdf").write_bytes(doc.tobytes(no_new_id=True))
        with pymupdf.open() as flat:
            scan = flat.new_page(width=W, height=H)
            pixels = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
            scan.insert_image(scan.rect, stream=pixels.tobytes("png"))
            (directory / "pair-scan.pdf").write_bytes(flat.tobytes(no_new_id=True))


def residuals(shape, rect):
    """Non-white fraction in known regions of a full-page picture, ignoring overlays."""
    with Image.open(BytesIO(shape.image.blob)) as source:
        image = source.convert("RGBA")
        white = Image.new("RGB", image.size, "white")
        white.paste(image, mask=image.getchannel("A"))
        x, y, r, b = rect
        left, top = shape.crop_left, shape.crop_top
        sx = (1 - left - shape.crop_right) / (r - x)
        sy = (1 - top - shape.crop_bottom) / (b - y)
        results = {}
        for label, region in zip(["left", "right", "title"], BOXES + [(46, 15, 370, 108)]):
            x0, y0, x1, y1 = region
            bounds = ((left + (x0 - x) * sx) * image.width,
                      (top + (y0 - y) * sy) * image.height,
                      (left + (x1 - x) * sx) * image.width,
                      (top + (y1 - y) * sy) * image.height)
            hist = white.crop(bounds).convert("L").histogram()
            results[label] = round(sum(hist[:245]) / max(1, sum(hist)), 5)
        return results


def inspect(path):
    deck = Presentation(path)
    pages = []
    for slide in deck.slides:
        texts, pictures, backgrounds = [], [], []
        for shape in slide.shapes:
            x, y = shape.left, shape.top
            rect = [round(x * W / deck.slide_width, 1), round(y * H / deck.slide_height, 1),
                    round((x + shape.width) * W / deck.slide_width, 1),
                    round((y + shape.height) * H / deck.slide_height, 1)]
            if shape.has_text_frame and shape.text.strip():
                texts.append({"text": shape.text, "rect": rect})
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                if rect[0] <= 2 and rect[1] <= 2 and rect[2] >= W-2 and rect[3] >= H-2:
                    backgrounds.append({"rect": rect, "nonwhite": residuals(shape, rect)})
                else:
                    pictures.append(rect)
        joined = "".join("".join(t["text"] for t in texts).split())
        pages.append({"texts": texts, "pictures": pictures, "backgrounds": backgrounds,
                      "counts": [len(texts), len(pictures), len(backgrounds)],
                      "matched_titles": sum("".join(t.split()) in joined for t in TITLES),
                      "matched_bounds_5pt": sum(any(max(abs(a-b) for a, b in zip(box, rect)) <= 5
                                                    for rect in pictures) for box in BOXES)})
    return pages


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="*", help="PPTX files, omit to generate fixtures")
    args = parser.parse_args()
    if not args.files:
        fixtures(Path(__file__).parent / "examples")
    for path in args.files:
        print(json.dumps({"file": str(path), "pages": inspect(path)}, ensure_ascii=False))
