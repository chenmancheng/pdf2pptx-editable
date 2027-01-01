"""Preserve the vector backplate while keeping independent photos movable."""
import pymupdf
from pptx.util import Pt


def layers(page, blocks):
    images = [b for b in blocks if b["type"] == 1]
    if page.rotation or not (len(images) > 30 or len(page.get_drawings()) > 2):
        return None
    # Work on an isolated page: a photo XObject can be shared by other pages.
    with pymupdf.open() as doc:
        doc.insert_pdf(page.parent, from_page=page.number, to_page=page.number,
                       links=False, annots=False)
        copy = doc[0]
        copy.add_redact_annot(copy.rect, fill=False, cross_out=False)
        copy.apply_redactions(images=0, graphics=0)
        if copy.get_text().strip():
            return None
        scale = min(3, 1920 / max(copy.rect.width, copy.rect.height))
        matrix = pymupdf.Matrix(scale, scale)
        movable = []
        if len(images) <= 80:
            info = copy.get_image_info(xrefs=True)
            rects = [pymupdf.Rect(item["bbox"]) for item in info]
            ids = [item["xref"] for item in info]
            original = copy.get_pixmap(matrix=matrix)
            for rect, xref in zip(rects, ids):
                if (not xref or ids.count(xref) != 1 or min(rect.width, rect.height) < 14
                        or not copy.rect.contains(rect)
                        or not .003 < rect.get_area()/copy.rect.get_area() < .65):
                    continue
                if any(other is not rect and (other & rect).get_area() >
                       .035 * min(other.get_area(), rect.get_area())
                       and other.get_area() < .65 * copy.rect.get_area()
                       for other in rects):
                    continue
                # Use rendered pixels to preserve clipping and colour transforms.
                clip = (rect * matrix).irect & original.irect
                patch = pymupdf.Pixmap(pymupdf.csRGB, clip, False)
                patch.copy(original, clip)
                movable.append((xref, {"bbox": tuple(clip / matrix)}, patch.tobytes("png")))
            for xref, _, _ in movable:
                copy.delete_image(xref)
        base = copy.get_pixmap(matrix=matrix).tobytes("png")
        return [({"bbox":tuple(copy.rect)}, base)] + [(box, data) for _,box,data in movable]


def editing_space(lines, frame, line, area, scale):
    """Extend only to the nearest intersecting line or canvas edge."""
    rect = pymupdf.Rect(line["bbox"])
    # PostScript names may trigger a much wider fallback in desktop Office.
    aliases = {"TimesNewRomanPS-BoldMT": "Times New Roman",
               "TimesNewRomanPSMT": "Times New Roman",
               "HelveticaNeueLT-Roman": "Arial", "HelveticaNeueLT-Bold": "Arial",
               "Univers-CondensedOblique": "Arial Narrow"}
    for run in frame.text_frame.paragraphs[0].runs:
        if run.font.name in aliases:
            run.font.name = aliases[run.font.name]
    right = area.x1
    for other in lines:
        if other is line:
            continue
        x, top, _, bottom = other["bbox"]
        if x >= rect.x1 and min(bottom, rect.y1)-max(top, rect.y0) > .35 * rect.height:
            right = min(right, x)
    room = min(rect.width * .6, right - rect.x1 - 1)
    if room > 0:
        frame.width += Pt(room * scale)
    # Keep the vertical centre fixed while allowing for font substitution.
    extra = min(rect.y0, area.y1-rect.y1, .16 * rect.height)
    if extra > 0:
        frame.top -= Pt(extra * scale)
        frame.height += 2 * Pt(extra * scale)
