"""Detect isolated illustrations on smooth paper, including a cropped lower edge."""
import cv2
import numpy as np


def paper_subjects(image, blocked):
    h, w = blocked.shape
    dark = (image.min(axis=2) < 155).astype(np.uint8)
    dark[blocked > 0] = 0
    groups = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((11, 11), np.uint8))
    for contour in cv2.findContours(groups, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, dx, dy = cv2.boundingRect(contour)
        if not .025 < dx * dy / (h * w) < .38 or min(x, y, w-x-dx) < 24:
            continue
        if cv2.contourArea(contour) < dx * dy * .33:
            continue
        mask = np.zeros_like(dark)
        cv2.drawContours(mask, [contour], 0, 255, -1)
        mask = cv2.dilate(mask, np.ones((7, 7), np.uint8))
        outer = cv2.dilate(mask, np.ones((27, 27), np.uint8))
        if np.any(outer & blocked):
            continue
        ring = image[(outer > 0) & (cv2.dilate(mask, np.ones((7,7), np.uint8)) == 0)]
        if (len(ring) < 100 or np.percentile(ring, 2) < 158
                or ring.std(axis=0).max() > 18):
            continue
        l, t, width, height = cv2.boundingRect(mask)
        yield (l, t, l+width, t+height), mask[t:t+height,l:l+width]
