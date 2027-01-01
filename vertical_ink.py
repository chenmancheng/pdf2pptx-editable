"""Detect upright columns of cool ink on warm textured illustrations."""
import cv2
import numpy as np


def column(crop, text):
    h, w = crop.shape[:2]
    n = len(text)
    if not (3 <= n <= 10 and 25 <= w <= 140 and .78*n*w <= h <= 1.55*n*w
            and all('一' <= ch <= '鿿' for ch in text)):
        return None
    blue, green, red = cv2.split(crop.astype(np.int16))
    if np.median(red-blue) < 30:
        return None
    core = (blue-red > 20) & (red < 85)
    # Each character must have a separate, substantial cluster of ink.
    for band in np.array_split(core, n):
        if not .08 < band.mean() < .58:
            return None
    mask = cv2.dilate(core.astype(np.uint8)*255, np.ones((5,5), np.uint8))
    return mask, np.median(crop[core], axis=0)


def restore_grain(source, fixed, holes):
    """Transfer fine paper grain from unmasked pixels without copying contours."""
    sample = source.astype(np.float32)
    detail = sample - cv2.GaussianBlur(sample, (7, 7), 1.3)
    clear = cv2.dilate(holes, np.ones((7, 7), np.uint8)) == 0
    grain = detail[clear & (np.abs(detail).max(axis=2) < 12)]
    if len(grain) < 64:
        return fixed
    grain -= grain.mean(axis=0)
    rows, cols = holes.shape
    noise = np.random.default_rng(0).choice(grain, size=(rows, cols))
    texture = cv2.GaussianBlur(noise, (3, 3), .65) * 2
    return np.clip(fixed.astype(np.float32) + texture, 0, 255).astype(np.uint8)
