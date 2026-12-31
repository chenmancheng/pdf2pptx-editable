"""Conservative post-edit fitting for Chinese presentations."""
from io import BytesIO
from math import floor
from unicodedata import east_asian_width
from zipfile import ZipFile

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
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


def _units(line):
    return sum(1 if east_asian_width(c) in "WFA" else .65 for c in line)


def _boxes(shapes):
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from _boxes(shape.shapes)
        elif shape.has_text_frame and len(shape.text.strip()) >= 4:
            yield shape


def fit(shape, *, extended=False):
    if shape is None:
        return None
    frame = shape.text_frame
    paragraphs = frame.paragraphs
    runs = [run for para in paragraphs for run in para.runs if run.text]
    styles = {(run.font.name, run.font.size, run.font.bold, run.font.italic) for run in runs}
    if len(styles) != 1 or len(shape.text) > 256:
        return None
    name, size, _, italic = styles.pop()
    if not size or name not in {"Microsoft YaHei", "微软雅黑", "宋体", "SimSun"} or italic:
        return None
    width = (shape.width - frame.margin_left - frame.margin_right) / 12700
    height = (shape.height - frame.margin_top - frame.margin_bottom) / 12700
    # Rotation and group scaling apply to the entire local coordinate system.
    # Use the shape's own dimensions, not an axis-aligned screen rectangle.
    lines = shape.text.replace("\v", "\n").split("\n")
    units = max(map(_units, lines))
    if extended:
        if any(p.level or p.space_before or p.space_after or p.line_spacing not in (None, 1.0)
               for p in paragraphs) or "\t" in shape.text:
            return None
        # In whole-slide mode avoid shrinking short labels or changing the
        # original OCR baseline solely to add cross-renderer safety margins.
        if size.pt * units <= width * 1.005 and size.pt * 1.25 * len(lines) <= height:
            return False
    limit = floor(10 * min(width / (units * 1.01 + .65), height / (1.28 * len(lines)))) / 10
    if limit >= size.pt:
        return False
    if limit < 14:
        return None
    for run in runs:
        run.font.size = Pt(limit)
    return True


def _fit_page(slide):
    top_level = {s.shape_id for s in slide.shapes}
    for box in _boxes(slide.shapes):
        result = fit(box, extended=True)
        # Preserve the lower edge when the line below is occupied. Only
        # borrow empty space above an unrotated, top-level multiline box.
        lines = 1 + box.text.count("\n") + box.text.count("\v")
        if (result is None and lines > 1 and not box.rotation
                and box.shape_id in top_level):
            frame = box.text_frame
            target = Pt(14.5 * 1.28 * lines) + frame.margin_top + frame.margin_bottom
            extra = target - box.height
            ceiling = box.top - extra - Pt(2)
            if (0 < extra <= Pt(12) and ceiling >= 0 and
                    all(s.shape_id == box.shape_id or
                        (s.left == s.top == 0 and not s.has_text_frame and
                         s.width >= box.left + box.width and s.height >= box.top + box.height)
                        or s.left >= box.left + box.width or s.left + s.width <= box.left
                        or s.top >= box.top + box.height or s.top + s.height <= ceiling
                        for s in slide.shapes)):
                original = box.top, box.height
                box.top -= extra
                box.height = target
                result = fit(box, extended=True)
                if result is None:
                    box.top, box.height = original
                else:
                    result = True
        yield result


def repair(data, pages, scope="title"):
    """Keep untouched parts byte-identical. Whole-slide fitting is opt-in."""
    if scope not in {"title", "all"}:
        raise ValueError("Invalid fitting scope")
    changed, review = {}, []
    count = 0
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
            if scope == "title":
                results = [fit(title(slide))]
            else:
                results = list(_fit_page(slide))
            if not results or None in results:
                review.append(page)
            if any(results):
                count += results.count(True)
                changed[str(slide.part.partname).lstrip("/")] = slide.part.blob
        if not changed:
            return data, 0, review
        out = BytesIO()
        with ZipFile(out, "w") as dest:
            for part in parts:
                payload = changed.get(part.filename)
                dest.writestr(part, payload if payload is not None else source.read(part))
        return out.getvalue(), count, review
