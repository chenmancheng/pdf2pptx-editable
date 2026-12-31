"""Reserve editing room without changing centered glyph positions."""
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN, MSO_AUTO_SIZE
from pptx.util import Pt


def reserve(slide, width, height):
    boxes = [s for s in slide.shapes if s.has_text_frame and s.text.strip()]
    for box in boxes:
        frame = box.text_frame
        if (box.rotation or len(box.text.strip()) < 4 or
                frame.paragraphs[0].alignment != PP_ALIGN.CENTER):
            continue
        left, right = box.left, box.left + box.width
        pad = min(left, width - right, int(box.width * .28))
        for other in slide.shapes:
            if other.shape_id == box.shape_id:
                continue
            if other.top >= box.top + box.height or other.top + other.height <= box.top:
                continue
            if not other.has_text_frame and other.width >= width * .95:
                continue
            gap = max(other.left - right, left - other.left - other.width)
            if gap >= 0 or other.has_text_frame:
                pad = min(pad, gap - Pt(3))
        if pad > Pt(1):
            box.left -= pad
            box.width += 2 * pad
        frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE

    # Only use vertical space when the original center stays fixed.

    for box in boxes:
        if (box.rotation or len(box.text.strip()) < 4 or
                box.text_frame.vertical_anchor != MSO_ANCHOR.MIDDLE):
            continue
        top, bottom = box.top, box.top + box.height
        pad = min(top, height - bottom, int(box.height * .55))
        for other in slide.shapes:
            if other.shape_id == box.shape_id:
                continue
            if other.left >= box.left + box.width or other.left + other.width <= box.left:
                continue
            if not other.has_text_frame and other.width >= width * .95:
                continue
            gap = max(other.top - bottom, top - other.top - other.height)
            if gap >= 0 or other.has_text_frame:
                pad = min(pad, gap - Pt(2))
        if pad > Pt(.1):
            box.top -= pad
            box.height += 2 * pad
