"""Sample solid glyph interiors separately from label fills and frames."""
import cv2
import numpy as np


def sample_label(image, box):
    x, y, r, b = box
    h, w = b-y, r-x
    if h < 10 or w < h or h > 200:
        return None
    pad = min(14, max(6, h//5))
    l, t = max(0, x-pad), max(0, y-pad)
    roi = image[t:b+pad, l:r+pad]
    center = image[y+h//6:b-h//6, x+w//12:r-w//12]
    base = np.median(center.reshape(-1, 3), axis=0).astype(np.float32)
    delta = roi.astype(np.float32) - base
    dist = np.abs(delta).max(axis=2)
    inside = np.zeros(dist.shape, bool)
    inside[y-t:b-t, x-l:r-l] = True
    if (dist[inside] < 24).mean() < .48:
        return None

    # Exclude components extending into the page, including the cream outside a badge.
    _, ids = cv2.connectedComponents((dist > 24).astype(np.uint8))
    rim = np.concatenate((ids[0], ids[-1], ids[:, 0], ids[:, -1]))
    eligible = (ids > 0) & ~np.isin(ids, rim)
    strong = inside & eligible & (dist > 50)
    if strong.sum() < max(12, .012*w*h) or strong.sum() > .48*w*h:
        return None
    # Use the dominant direction of contrast, then the most opaque stroke pixels.
    vectors = delta[strong] / dist[strong, None]
    direction = np.median(vectors, axis=0)
    same = (np.abs(vectors-direction).max(axis=1) < .36)
    if same.mean() < .72:
        return None
    ink = np.zeros_like(inside)
    ink[strong] = same
    if np.ptp(np.nonzero(ink)[1]) < w*.48:
        return None
    opaque = ink & (dist >= np.percentile(dist[ink], 85))
    color = np.median(roi[opaque], axis=0).round().astype(np.uint8)
    if np.ptp(base) < 38 and np.mean(base) > 160:
        return color, None

    # The eraser may sample only the label's own fill, never the outside or border.
    # OCR boxes sometimes clip the right half of a punctuation mark.
    ink |= eligible & np.isin(ids, np.unique(ids[ink]))
    nearby = cv2.dilate(ink.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    erase = nearby & (eligible | (dist <= 24))
    donors = ((dist < 24) & ~erase).astype(np.float32)
    sigma = max(3., h*.13)
    weights = cv2.GaussianBlur(donors, (0, 0), sigma)
    weighted = cv2.GaussianBlur(roi*donors[:, :, None], (0, 0), sigma)
    filled = weighted / np.maximum(weights[:, :, None], .001)
    filled[weights < .03] = base
    return color, (l, t, erase.astype(np.uint8)*255, filled.round().clip(0, 255).astype(np.uint8))
