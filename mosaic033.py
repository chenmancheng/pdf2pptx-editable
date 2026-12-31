"""Precision cleanup for dark, narrow text runs on light artwork."""

import cv2
import numpy as np


def try_text_mask(gray, text):
    """Choose a narrow mask where a pale, letterboxed crop has clear text."""
    height, width = gray.shape
    letters = sum(char.isalnum() for char in text)
    if letters < 5 or width < 3 * height or height < 18:
        return None

    dark_reference, six_percent, background = np.percentile(gray, [3, 6, 50])
    # The existing stroke mask already handles denser, high-contrast crops.
    if dark_reference > 92 or six_percent < 115 or background < 185:
        return None

    seed = cv2.inRange(gray, 0, int(np.clip(dark_reference + 42, 110, 148)))
    rows, columns = np.nonzero(seed)
    if len(rows) < .028 * gray.size:
        return None
    slope, intercept = np.polyfit(columns, rows, 1)
    line_offsets = rows - (slope * columns + intercept)
    if abs(slope) > .26 or np.std(line_offsets) > .16 * height:
        return None
    # Avoid expanding an isolated decoration merely because OCR reported a box.
    occupancy = np.count_nonzero(np.bincount(columns, minlength=width))
    if occupancy < .44 * width or np.ptp(columns) < .75 * width:
        return None

    radius = int(np.clip(round(width / letters * .13), 3, 6))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1,) * 2)
    return cv2.dilate(seed, kernel)


def repair_text_strokes(source, background, stroke_mask):
    """Inpaint small stroke masks at full resolution and preserve neighboring art."""
    if not stroke_mask.any():
        return
    restored = cv2.inpaint(source, stroke_mask, 4, cv2.INPAINT_TELEA)
    cv2.copyTo(restored, stroke_mask, background)
