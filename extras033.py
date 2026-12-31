"""Detect pale repeated panels by paper-relative color, including faint shadows."""
import cv2
import numpy as np

from cards033 import find_repeated_cards


def find_label_panels(image, blocked):
    """Restrict the paper-color fallback to highly uniform, pale pages."""
    h, w = image.shape[:2]
    if w < 768 or not blocked.any():
        return []
    size = (768, round(h * 768 / w))
    reduced = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
    paper = np.median(reduced.reshape(-1, 3), axis=0).astype(np.uint8)
    if paper.min() < 210:
        return []
    delta = cv2.absdiff(reduced, tuple(map(int, paper))).max(axis=2)
    if np.mean(delta <= 10) < .54:
        return []
    # Use the same outline, text containment, clear ring and overlap guards.
    contrast = np.where(delta > 10, 0, 255).astype(np.uint8)
    panels = find_repeated_cards(
        cv2.cvtColor(contrast, cv2.COLOR_GRAY2BGR),
        cv2.resize(blocked, size, interpolation=cv2.INTER_AREA))
    result = []
    for (x, y, r, b), alpha in panels:
        if not 2.5 < (r - x) / (b - y) < 5:
            return []
        box = tuple(round(value * factor) for value, factor in
                    zip((x, y, r, b), (w/size[0], h/size[1]) * 2))
        l, t, right, bottom = box
        result.append((box, cv2.resize(alpha, (right-l, bottom-t))))
    return result

