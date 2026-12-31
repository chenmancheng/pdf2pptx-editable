"""Conservative post-edit fitting for single-line Chinese slide titles."""
from io import BytesIO
from math import floor
from unicodedata import east_asian_width
from zipfile import ZipFile

from pptx import Presentation
from pptx.util import Pt


def title(slide):
    candidates = []
    for shape in slide.shapes:
        if not shape.has_text_frame or shape.rotation or len(shape.text.strip()) < 4:
            continue
        frame = shape.text_frame
        if len(frame.paragraphs) != 1 or "\v" in shape.text:
            continue
        runs = frame.paragraphs[0].runs
        sizes = [run.font.size for run in runs if run.font.size]
        if sizes:
            candidates.append((max(sizes), -shape.top, shape))
    return max(candidates, key=lambda item: item[:2])[2] if candidates else None


def fit(shape):
    if shape is None:
        return None
    frame = shape.text_frame
    runs = frame.paragraphs[0].runs
    styles = {(run.font.name, run.font.size, run.font.bold, run.font.italic) for run in runs}
    if len(styles) != 1 or len(shape.text) > 256:
        return None
    name, size, _, italic = styles.pop()
    if name not in {"Microsoft YaHei", "微软雅黑", "宋体", "SimSun"} or italic:
        return None
    width = (shape.width - frame.margin_left - frame.margin_right) / 12700
    height = (shape.height - frame.margin_top - frame.margin_bottom) / 12700
    # Full-width CJK uses one em. Allow some room for font substitution.
    units = sum(1 if east_asian_width(c) in "WFA" else .65 for c in shape.text)
    limit = floor(10 * min(width / (units * 1.01 + .65), height / 1.28)) / 10
    if limit >= size.pt:
        return False
    if limit < 14:
        return None
    for run in runs:
        run.font.size = Pt(limit)
    return True


def repair(data, pages):
    """Keep untouched parts byte-identical, including group and media contents."""
    changed, review = {}, []
    with ZipFile(BytesIO(data)) as source:
        parts = source.infolist()
        if (len(parts) > 5000 or len(set(source.namelist())) != len(parts)
                or sum(i.file_size for i in parts) > 240 * 1024**2
                or any(i.filename.lower().endswith("vbaproject.bin") for i in parts)):
            raise ValueError("Unsupported package")
        deck = Presentation(BytesIO(data))
        if not pages or min(pages) < 1 or max(pages) > len(deck.slides):
            raise ValueError("Invalid page")
        for page in sorted(set(pages)):
            slide = deck.slides[page - 1]
            result = fit(title(slide))
            if result is None:
                review.append(page)
            elif result:
                changed[str(slide.part.partname).lstrip("/")] = slide.part.blob
        if not changed:
            return data, 0, review
        out = BytesIO()
        with ZipFile(out, "w") as dest:
            for part in parts:
                payload = changed.get(part.filename)
                dest.writestr(part, payload if payload is not None else source.read(part))
        return out.getvalue(), len(changed), review
