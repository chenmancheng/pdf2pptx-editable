"""Local OCR and image region hints for the PDF2PPT segmented renderer."""
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from rapidocr_onnxruntime import RapidOCR


@lru_cache(maxsize=1)
def _reader():
    return RapidOCR(intra_op_num_threads=3, inter_op_num_threads=1)


def scan_elements(pdf_path: Path, page_index: int):
    """Return PDF2PPT text elements and separate image hints in PDF points."""
    with pymupdf.open(pdf_path) as doc:
        page = doc[page_index]
        width, height = page.rect.width, page.rect.height
        zoom = min(2.0, 2100 / max(width, height))
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    lines, _ = _reader()(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    text = []
    # Estimate a flat paper colour from the outer margins. This heuristic
    # prioritises self-contained pictures on uncluttered slides.
    border = np.concatenate((rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]))
    paper = np.median(border, axis=0).astype(np.uint8)
    diff = cv2.absdiff(rgb, tuple(map(int, paper)))
    ink = (diff.max(axis=2) > 15).astype(np.uint8)
    for points, value, confidence in lines or []:
        if not value.strip() or float(confidence) < 0.55:
            continue
        points = np.asarray(points)
        x, y = points.min(axis=0)
        r, b = points.max(axis=0)
        cv2.rectangle(ink, (int(x)-4, int(y)-4), (int(r)+4, int(b)+4), 0, -1)
        text.append(dict(type="text", text=value.strip(), source="ocr",
                         bbox_pt=[float(k / zoom) for k in (x, y, r, b)],
                         font_size_pt=float((b-y) / zoom * 0.85)))
    if not text:
        raise ValueError(f"第 {page_index+1} 页未识别出可编辑文字。")
    merged = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    contours, _ = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    regions = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        area = w*h / ink.size
        if 0.005 <= area <= 0.72 and cv2.contourArea(contour) > w*h*0.25:
            regions.append({"bbox_pt": [k/zoom for k in (x, y, x+w, y+h)]})
    return text, regions

