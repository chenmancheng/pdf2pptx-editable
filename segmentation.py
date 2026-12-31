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

def supplemental_regions(image, text_mask):
    """Extract bounded foreground subjects only when normal segmentation found nothing.

    Returns a list of (rectangle, alpha mask) pairs at the source resolution.
    """
    height, width = image.shape[:2]
    scale = min(1.0, 700 / width)
    small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    sh, sw = small.shape[:2]
    guard = cv2.resize(text_mask, (sw, sh), interpolation=cv2.INTER_AREA) > 0
    guard = cv2.dilate(guard.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    # Hue suppresses the cream paper shared by many scanned illustrations.
    saturation = hsv[:, :, 1]
    hue = hsv[:, :, 0]
    color = (saturation > 95) & ((hue > 33) | (saturation > 133))
    ink = ((gray < 95) | color).astype(np.uint8)
    ink[guard] = 0
    ranked = []
    for width_px in (1, 5):
        core = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((width_px, width_px), np.uint8))
        grouped = cv2.morphologyEx(core, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        grouped = cv2.dilate(grouped, np.ones((5, 5), np.uint8))
        grouped[guard] = 0
        contours, _ = cv2.findContours(grouped, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x, y, dx, dy = cv2.boundingRect(contour)
            area = dx * dy
            if not .0016 <= area / ink.size <= .39 or max(dx, dy) > 3.2 * min(dx, dy):
                continue
            if cv2.contourArea(contour) < area * .24:
                continue
            support = ink[y:y+dy, x:x+dx]
            if np.count_nonzero(support) < .15 * area:
                continue
            strong_color = color[y:y+dy, x:x+dx] & (support > 0)
            strength = np.count_nonzero(strong_color)
            if strength < .065 * area or guard[y:y+dy, x:x+dx].any():
                continue
            if area < ink.size * .019:
                # A dark, compact accent may be a valid subject, such as a hanging
                # star. Pale small patches are often incomplete illustration details.
                dark_color = (gray[y:y+dy, x:x+dx] < 108) & strong_color
                if (np.count_nonzero(dark_color & (hue[y:y+dy, x:x+dx] > 90)) < .22 * area or
                        max(dx, dy) > 1.45 * min(dx, dy) or
                        x == 0 or y == 0 or x + dx == sw or y + dy == sh):
                    continue
            alpha = np.zeros((sh, sw), dtype=np.uint8)
            cv2.drawContours(alpha, [contour], -1, 255, cv2.FILLED)
            if area >= ink.size * .08 and width_px > 1:
                # Recover lighter interiors and limbs from the neighborhood of the
                # saturated seed. Keep this bounded to the original subject window.
                roi = alpha[y:y+dy, x:x+dx]
                allowed = ((saturation[y:y+dy, x:x+dx] > 46) |
                           (gray[y:y+dy, x:x+dx] < 164))
                neighborhood = cv2.dilate(roi, np.ones((67, 67), np.uint8)) > 0
                allowed &= neighborhood & ~guard[y:y+dy, x:x+dx]
                enriched = cv2.morphologyEx((allowed | (roi>0)).astype(np.uint8),
                                            cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
                parts, _ = cv2.findContours(enriched, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                shape = np.zeros_like(roi)
                if parts:
                    cv2.drawContours(shape, [max(parts, key=cv2.contourArea)], -1, 255, cv2.FILLED)
                    alpha[y:y+dy, x:x+dx] = shape
            ranked.append((strength, (x, y, dx, dy), alpha))

    # Saturated purple subjects can be smaller than the general illustration
    # threshold. Require an isolated, compact silhouette to exclude large fills.
    purple = ((hue >= 122) & (hue <= 159) & (saturation >= 48) & (gray < 153))
    purple[guard] = False
    purple_grouped = cv2.morphologyEx(purple.astype(np.uint8), cv2.MORPH_CLOSE,
                                      np.ones((7, 7), np.uint8))
    contours, _ = cv2.findContours(purple_grouped, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for contour in contours:
        x, y, dx, dy = cv2.boundingRect(contour)
        area = dx * dy
        if not .0018 <= area / ink.size <= .016 or max(dx, dy) > 2 * min(dx, dy):
            continue
        if cv2.contourArea(contour) < .35 * area:
            continue
        left, top = max(0, x-10), max(0, y-10)
        right, bottom = min(sw, x+dx+10), min(sh, y+dy+10)
        window = np.s_[top:bottom, left:right]
        core = np.zeros((bottom-top, right-left), dtype=np.uint8)
        local_contour = contour - np.array([left, top], dtype=np.int32)
        cv2.drawContours(core, [local_contour], -1, 1, cv2.FILLED)
        outer = cv2.dilate(core, np.ones((15, 15), np.uint8)) > 0
        seed = purple[window] & (core > 0)
        model = np.full(core.shape, cv2.GC_BGD, dtype=np.uint8)
        model[outer] = cv2.GC_PR_BGD
        model[core > 0] = cv2.GC_PR_FGD
        model[seed] = cv2.GC_FGD
        model[guard[window]] = cv2.GC_BGD
        if not np.any(model == cv2.GC_FGD) or not np.any(model == cv2.GC_BGD):
            continue
        cv2.grabCut(small[window], model, None, None, None, 2, cv2.GC_INIT_WITH_MASK)
        silhouette = np.isin(model, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)
        parts, _ = cv2.findContours(silhouette, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not parts:
            continue
        alpha = np.zeros((sh, sw), dtype=np.uint8)
        cv2.drawContours(alpha[window], [max(parts, key=cv2.contourArea)], -1, 255, cv2.FILLED)
        if np.any(alpha[guard]):
            continue
        x, y, dx, dy = cv2.boundingRect(alpha)
        ranked.append((area, (x, y, dx, dy), alpha))

    pairs = []
    for _, (x, y, dx, dy), alpha in sorted(ranked, key=lambda item: item[0], reverse=True):
        left, top = int(x/scale), int(y/scale)
        right, bottom = min(width, round((x+dx)/scale)), min(height, round((y+dy)/scale))
        rect = left, top, right, bottom
        if any(left < r and l < right and top < b and t < bottom for (l, t, r, b), _ in pairs):
            continue
        crop = alpha[y:y+dy, x:x+dx]
        alpha = cv2.resize(crop, (right-left, bottom-top), interpolation=cv2.INTER_LINEAR)
        if not np.any((alpha > 0) & (text_mask[top:bottom, left:right] > 0)):
            pairs.append((rect, alpha))
        if len(pairs) == 3:
            break
    return pairs
