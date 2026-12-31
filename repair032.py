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
