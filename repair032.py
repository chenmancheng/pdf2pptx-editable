"""Repair vacated foreground footprints using nearby background samples."""
import cv2
import numpy as np


def repair_object_background(source, background, object_mask, protected):
    """Update the vacated pixels while preserving the rest of the slide."""
    holes = cv2.bitwise_and(object_mask, cv2.bitwise_not(protected))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(holes)
    page_height, page_width = holes.shape
    for index in range(1, count):
        x, y, width, height, area = stats[index]
        if area < 64:
            continue
        margin = 38
        view = np.s_[max(0,y-margin):min(page_height,y+height+margin),
                     max(0,x-margin):min(page_width,x+width+margin)]
        local = source[view]
        # Guard the interpolation against residual antialiasing at object edges.
        blocked = cv2.bitwise_or(object_mask[view], protected[view])
        blocked = cv2.dilate(blocked, np.ones((13, 13), dtype=np.uint8))
        scale = max(1, round(max(width, height) / 145))
        size = (max(2, local.shape[1] // scale), max(2, local.shape[0] // scale))
        reduced = cv2.resize(local, size, interpolation=cv2.INTER_AREA)
        marks = cv2.resize(blocked, size, interpolation=cv2.INTER_AREA)
        if not np.any(marks == 0):
            continue
        filled = cv2.inpaint(reduced, (marks > 0).astype(np.uint8), 5, cv2.INPAINT_TELEA)
        filled = cv2.resize(filled, (local.shape[1], local.shape[0]), interpolation=cv2.INTER_LINEAR)
        pixels = labels[view] == index
        background[view][pixels] = filled[pixels]
    return background


def bridge_paper_line(image, rect):
    """Split a dark illustration from a light paper texture with a crossing rule.

    Only infer a hidden stroke if both exposed ends agree on colour, thickness
    and tangent. Mirror clean paper from the perimeter instead of scaling a
    low-resolution inpaint over a large rectangular hole.
    """
    x, y, r, b = rect
    h, w = b - y, r - x
    margin = 36
    if min(h, w) < 90 or w > 2 * h or x < margin or r + margin > image.shape[1]:
        return None
    crop = image[y:b, x:r]
    bands = np.concatenate((image[y:b, x-margin:x], image[y:b, r:r+margin]), axis=1)
    tone = bands.min(axis=2)
    if (np.mean(tone >= 240) < .95 or np.mean(tone < 155) > .002
            or np.mean(crop.min(axis=2) < 115) < .055):
        return None
    if np.mean(tone >= 246) < .75:
        return None
    # Track the centre of each column's sole run in the two narrow side strips.
    line = tone < 236
    yy, xx = np.where(line)
    if len(yy) < 3 * margin:
        return None
    coords = np.r_[np.arange(-margin, 0), np.arange(w, w+margin)]
    centers = np.array([np.median(yy[xx == i]) if line[:, i].any() else np.nan
                        for i in range(2 * margin)])
    valid = np.isfinite(centers)
    if np.mean(valid) < .95:
        return None
    slope, offset = np.polyfit(coords[valid], centers[valid], 1)
    if abs(slope) > .35 or np.max(np.abs(centers[valid] - (coords[valid]*slope + offset))) > 2:
        return None
    if np.min(centers[valid]) < 12 or np.max(centers[valid]) > h-12:
        return None
    outside = line & (np.abs(np.arange(h)[:, None] - (coords*slope + offset)) > 6)
    if np.mean(outside) > .003:
        return None

    for i in (0, margin):
        selected = (coords >= coords[i]) & (coords <= coords[i+margin-1]) & valid
        tangent = np.polyfit(coords[selected], centers[selected], 1)[0]
        if abs(tangent - slope) > .085:
            return None
    ys, xs = np.indices((h, w))
    distance = np.abs(ys - (slope * xs + offset))
    # Keep the dark border of the subject intact where it crosses the rule.
    ink = crop.min(axis=2) < 239
    seed = ink & ((distance > 6) | (crop.min(axis=2) < 151))
    if np.mean(seed[distance < 2]) < .12:
        return None
    seed = cv2.morphologyEx(seed.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    contours, _ = cv2.findContours(seed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    alpha = np.zeros_like(seed)
    for contour in contours:
        if cv2.contourArea(contour) >= 8:
            cv2.drawContours(alpha, [contour], -1, 255, -1)
    alpha = cv2.morphologyEx(alpha, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    if np.mean(alpha > 0) > .8:
        return None
    # Continue the sloping line by reusing observed cross-sections, translated
    # onto the fitted centreline.
    sample = np.abs(np.arange(w) % (2 * margin - 2) - margin + 1)
    sample[w//2:] += margin
    src_y = np.rint(ys + slope * (coords[sample] - xs)).astype(np.int32)
    src_y = np.clip(src_y, 0, h-1)
    # At the top/bottom of the patch a translated sample could import
    # shadow or a second line. Restrict the translation to the rule.
    paper = bands[ys, sample]
    paper[paper.min(axis=2) < 246] = np.median(bands[tone >= 246], axis=0)
    rule = distance < 6
    paper[rule] = bands[src_y, sample][rule]
    # Continue through gaps beside the illustration. Preserve paper already
    # free of colour, and remove isolated edge flecks adjacent to the feet.
    restored = crop.copy()
    erase = cv2.dilate(alpha, np.ones((9, 9), np.uint8)) > 0
    erase |= (crop.min(axis=2) < 247) | rule
    restored[erase] = paper[erase]
    # Don't lift a strip of pale paper with the foreground.
    alpha[(crop.min(axis=2) > 236) & (cv2.erode(alpha, np.ones((3, 3), np.uint8)) == 0)] = 0
    rgba = cv2.cvtColor(crop, cv2.COLOR_BGR2BGRA)
    rgba[:, :, 3] = alpha
    return rgba, restored


def cut_paper_object(image, rect, mask, blocked):
    """Allow a pale shadow to extend beyond a dark foreground's right/bottom edge."""
    x, y, r, b = rect
    if mask[y:b, x:r].any() or blocked[y:b, x:r].any():
        return None
    cut = bridge_paper_line(image, rect)
    if cut is None:
        return None
    right = min(r + 24, image.shape[1])
    bottom = min(b + 4, image.shape[0])
    # Refuse to borrow area from text, earlier crops, or contrasting artwork.
    if mask[y:bottom, x:right].any() or blocked[y:bottom, x:right].any():
        return (*cut, rect)
    tone = image[y:bottom, x:right].min(axis=2)
    if np.any(tone[b-y:] < 170) or np.any(tone[:, r-x:] < 170):
        return (*cut, rect)
    # Only collect pale strokes which continue into the original box.
    count, labels, stats, _ = cv2.connectedComponentsWithStats((tone < 241).astype(np.uint8))
    for k in range(1, count):
        left, top, _, _, area = stats[k]
        if area > 5 and (left >= r-x or top >= b-y):
            return (*cut, rect)
    larger = (x, y, right, bottom)
    expanded = bridge_paper_line(image, larger)
    return (*expanded, larger) if expanded is not None else (*cut, rect)
