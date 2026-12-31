"""Find repeated paper cards bounded by closed printed outlines."""

import cv2
import numpy as np


def find_repeated_cards(image, text_mask):
    """Return source-resolution (box, alpha) pairs for a coherent set of cards.

    Each mask includes the face of a card and its border. Compose the emitted
    card from the text-cleaned image, and retain the original editable labels
    as separate shapes. Call this only when ordinary foreground extraction
    produced no picture objects.
    """
    height, width = image.shape[:2]
    scale = min(1.0, 768 / width)
    small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    rows, columns = small.shape[:2]
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    labels = cv2.resize(text_mask, (columns, rows), interpolation=cv2.INTER_AREA) > 0
    candidates = []
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    for level in (185, 220):
        ink = (gray < level).astype(np.uint8)
        ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        contours, _ = cv2.findContours(ink, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            if (not .22 * columns < w < .83 * columns or
                    not .075 * rows < h < .34 * rows or
                    min(x, y, columns - x - w, rows - y - h) < 8 or
                    cv2.contourArea(contour) < .64 * w * h):
                continue
            alpha = np.zeros((rows, columns), dtype=np.uint8)
            cv2.drawContours(alpha, [contour], -1, 255, cv2.FILLED)
            inner_text = labels[y:y+h, x:x+w]
            if not inner_text.any() or np.count_nonzero(
                    inner_text & (alpha[y:y+h, x:x+w] == 0)) > .02 * inner_text.sum():
                continue
            alpha = cv2.dilate(alpha, kernel)
            ring = (cv2.dilate(alpha, kernel) > 0) & (alpha == 0)
            # Avoid cutting a border printed over a photo or a richly colored fill.
            light_exterior = gray[ring]
            if light_exterior.size < 20 or np.mean(light_exterior > 189) < .93:
                continue
            if any(abs(x-a) < 9 and abs(y-b) < 9 and abs(w-c) < 14 and abs(h-d) < 8
                   for (a, b, c, d), _ in candidates):
                continue
            candidates.append(((x, y, w, h), alpha))

    groups = [
        [(box, alpha) for box, alpha in candidates
         if abs(box[2] - reference[2]) < .12 * reference[2]
         and abs(box[3] - reference[3]) < .12 * reference[3]]
        for reference, _ in candidates
    ]
    group = max(groups, key=len, default=[])
    if not 3 <= len(group) <= 7:
        return []
    occupied = np.zeros((rows, columns), dtype=bool)
    output = []
    for _, alpha in sorted(group, key=lambda item: item[0][1::-1]):
        if np.any((alpha > 0) & occupied):
            return []
        occupied |= alpha > 0
        x, y, w, h = cv2.boundingRect(alpha)
        left = round(x * width / columns)
        top = round(y * height / rows)
        right = round((x + w) * width / columns)
        bottom = round((y + h) * height / rows)
        mask = cv2.resize(alpha[y:y+h, x:x+w], (right-left, bottom-top),
                          interpolation=cv2.INTER_LINEAR)
        output.append(((left, top, right, bottom), mask))
    return output


def restore_paper(source, target, rect, blocked, alpha=None):
    """Avoid smearing distant colored decorations across nearly white paper."""
    x,y,r,b = rect
    h,w = blocked.shape
    view = np.s_[max(0,y-14):min(h,b+14), max(0,x-14):min(w,r+14)]
    samples = source[view][blocked[view] == 0]
    if len(samples) < 200:
        return
    paper = np.median(samples, axis=0)
    if paper.min() < (220 if alpha is not None else 238) or np.mean(np.max(abs(samples-paper),axis=1) < 14) < .80:
        return
    if alpha is None:
        target[y:b,x:r] = paper
    else:
        target[y:b,x:r][alpha > 0] = paper
