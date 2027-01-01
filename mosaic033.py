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


def clean_halos(background, text_mask, boxes):
    """Repair residual strokes on smooth paper, after returning to output pixels."""
    height, width = background.shape[:2]
    sy, sx = height / text_mask.shape[0], width / text_mask.shape[1]
    mask = cv2.resize(text_mask, (width, height), interpolation=cv2.INTER_NEAREST_EXACT)
    for left, top, right, bottom in boxes:
        x, y, r, b = round(left*sx), round(top*sy), round(right*sx), round(bottom*sy)
        if r-x < b-y or b-y < 12:
            continue
        radius = int(np.clip(round((b-y)*.14), 4, 14))
        pad = radius * 2 + 3
        if x < pad or y < pad or r+pad > width or b+pad > height:
            continue
        roi = background[y-pad:b+pad, x-pad:r+pad]
        core = np.zeros(roi.shape[:2], np.uint8)
        core[pad:-pad, pad:-pad] = mask[y:b, x:r]
        if not core.any():
            continue
        # Estimate a local colour gradient from the untouched perimeter.
        border = np.ones_like(core)
        border[4:-4, 4:-4] = 0
        yy, xx = np.nonzero(border)
        design = np.column_stack((xx, yy, np.ones(len(xx))))
        samples = roi[yy, xx].astype(np.float32)
        keep = np.ones(len(xx), bool)
        for _ in range(2):
            coef = np.linalg.lstsq(design[keep], samples[keep], rcond=None)[0]
            errors = np.max(np.abs(samples - design @ coef), axis=1)
            keep = errors <= max(7, np.percentile(errors, 82))
        if np.percentile(errors, 80) > 10:
            continue
        rows, cols = np.ogrid[:roi.shape[0], :roi.shape[1]]
        plane = np.clip(cols[..., None]*coef[0] + rows[..., None]*coef[1] + coef[2],
                        0, 255).round().astype(np.uint8)
        delta = cv2.absdiff(roi, plane).max(axis=2)
        # Components that continue out of the local window are likely artwork.
        _, ids, stats, _ = cv2.connectedComponentsWithStats((delta > 8).astype(np.uint8))
        protected = np.unique(ids[border != 0])
        wide = np.flatnonzero((stats[:, 2] > (r-x)*.65) & (stats[:, 3] < (b-y)*.2))
        safe = ~np.isin(ids, np.union1d(protected, wide))
        halo = cv2.dilate(core, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*radius+1,)*2))
        # Outside the ink mask only touch components connected to its edge.
        near = cv2.dilate(core, np.ones((5, 5), np.uint8))
        attached = np.unique(ids[near > 0])
        repair = safe & (halo > 0) & (delta > 8) & np.isin(ids, attached)
        if not repair.any() or repair.sum() > .35*(b-y)*(r-x):
            continue
        # A narrow feather avoids a visible contour around the retouch.
        alpha = cv2.GaussianBlur(cv2.dilate(repair.astype(np.uint8), np.ones((3, 3), np.uint8))
                                 .astype(np.float32), (5, 5), .85)
        alpha[repair] = 1
        alpha[~safe & (delta > 8)] = 0
        roi[:] = cv2.blendLinear(plane, roi, alpha, 1-alpha)
