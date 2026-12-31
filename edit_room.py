"""Reserve room for direct edits on OCR slides while limiting glyph displacement."""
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

    # Try symmetric vertical expansion before the asymmetric fallback.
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
    _asymmetric(slide, boxes, width, height)


def _asymmetric(slide, boxes, width, height):
    """Use a free side when equivalent expansion about the centre is blocked."""
    for box in boxes:
        frame = box.text_frame
        para = frame.paragraphs[0]
        if (len(frame.paragraphs) != 1 or len(para.runs) != 1 or box.rotation
                or para.alignment != PP_ALIGN.CENTER or len(box.text.strip()) < 4
                or frame.vertical_anchor != MSO_ANCHOR.MIDDLE):
            continue
        size = para.runs[0].font.size
        if not size:
            continue
        left, right = box.left, box.left + box.width
        top, bottom = box.top, box.top + box.height
        free_left, free_right, free_top = left, width - right, top
        for other in slide.shapes:
            if (other.shape_id == box.shape_id or
                    (not other.has_text_frame and other.width >= width * .95)):
                continue
            if top < other.top + other.height and other.top < bottom:
                if other.left < right and other.left + other.width > left:
                    free_left = free_right = free_top = 0
                    break
                if other.left >= right:
                    free_right = min(free_right, other.left - right - Pt(3))
                if other.left + other.width <= left:
                    free_left = min(free_left, left - other.left - other.width - Pt(3))
            if (other.left < right and other.left + other.width > left
                    and other.top + other.height <= top):
                free_top = min(free_top, top - other.top - other.height - Pt(3))

        # On a heading, leave space for an additional half-line of characters.
        if top < height * .2 and size >= Pt(22):
            units = sum(1 if ord(c) > 255 else .5 for c in box.text)
            goal = int(size * (units + (len(box.text) + 1) // 2 + .7))
            extra = goal - box.width
            if 0 < extra <= max(free_left, free_right):
                if extra <= size * .65:
                    if free_left > free_right:
                        box.left -= extra
                    box.width += extra
                elif free_right >= extra:
                    # Estimate the original left glyph edge in full CJK ems.
                    offset = max(0, int((box.width - units * size) / 2))
                    if free_right >= extra + offset:
                        box.left += offset
                        box.width = goal
                        para.alignment = PP_ALIGN.LEFT
        elif (box.width > width * .4 and len(box.text) >= 12
              and box.height < 1.8 * size and free_top >= size * 1.4):
            # Keep the bottom of line one approximately where it was; a second
            # line now flows into empty space above rather than onto a picture.
            new_bottom = top + int((box.height + 1.23 * size) / 2)
            new_height = int(2.55 * size)
            if new_bottom <= bottom and new_height - (new_bottom - top) <= free_top:
                frame.vertical_anchor = MSO_ANCHOR.BOTTOM
                box.top = new_bottom - new_height
                box.height = new_height
