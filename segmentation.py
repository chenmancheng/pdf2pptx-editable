"""Find coherent ink clusters on illustrated pages, excluding editable labels."""
import cv2
import numpy as np


def regions_for(image, text_mask, existing):
    """Return disjoint pixel rectangles; no returned pixel covers a text mask."""
    h, w = image.shape[:2]
    scale = min(1., 900 / w)
    small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    sh, sw = small.shape[:2]
    blocked = cv2.resize(text_mask, (sw, sh), interpolation=cv2.INTER_AREA)
    blocked = cv2.dilate(blocked, np.ones((7, 7), np.uint8))
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    # Pale watercolor backgrounds frequently connect unrelated illustrations.
    # Restrict seeds to bold strokes and saturated areas, then grow locally.
    ink = ((gray < 145) | (hsv[:, :, 1] > 103)).astype(np.uint8)
    ink[blocked > 0] = 0
    candidates = []
    for diameter in (13, 7):
        grouped = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((diameter, diameter), np.uint8))
        grouped[blocked > 0] = 0
        contours, _ = cv2.findContours(grouped, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x, y, dx, dy = cv2.boundingRect(contour)
            area = dx * dy
            if not .009 <= area / ink.size <= .52 or max(dx, dy) > 4 * min(dx, dy):
                continue
            strength = cv2.countNonZero(ink[y:y+dy, x:x+dx])
            if strength < area * .09:
                continue
            for padding in (4, 1, 0):
                rect = (max(0, int((x-padding)/scale)), max(0, int((y-padding)/scale)),
                        min(w, round((x+dx+padding)/scale)), min(h, round((y+dy+padding)/scale)))
                l, t, r, b = rect
                if not text_mask[t:b, l:r].any():
                    candidates.append((strength, rect))
                    break
    # Keep valid original crops as fallbacks when the artwork is low contrast.
    for l, t, r, b in existing:
        if not (0 <= l < r <= w and 0 <= t < b <= h):
            continue
        area = (r-l)*(b-t)
        if not .005 <= area/(h*w) <= .72 or text_mask[t:b, l:r].any():
            continue
        score = cv2.countNonZero(ink[int(t*scale):round(b*scale), int(l*scale):round(r*scale)])
        candidates.append((score * 1.03, (l, t, r, b)))
    accepted = []
    for _, rect in sorted(candidates, reverse=True):
        l, t, r, b = rect
        if any(l < x2 and x1 < r and t < y2 and y1 < b for x1,y1,x2,y2 in accepted):
            continue
        accepted.append(rect)
    return accepted
