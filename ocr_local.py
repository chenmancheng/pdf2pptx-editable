"""Local OCR and image region hints for the PDF2PPT segmented renderer."""
import gc
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from rapidocr_onnxruntime import RapidOCR
from rapidocr_onnxruntime.utils.infer_engine import ONNXRuntimeError


@lru_cache(maxsize=1)
def _reader():
    return RapidOCR(intra_op_num_threads=3, inter_op_num_threads=1)


def _recognize(rgb):
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    try:
        return _reader()(bgr)[0]
    except (MemoryError, ONNXRuntimeError) as exc:
        if not isinstance(exc, MemoryError) and "allocat" not in str(exc).lower():
            raise
    # Release the previous ONNX session and its buffers before retrying.
    _reader.cache_clear()
    gc.collect()
    height, width = bgr.shape[:2]
    scale = min(.8, 1280 / max(height, width))
    small = cv2.resize(bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    lines = _reader()(small)[0] or []
    factors = np.array([width / small.shape[1], height / small.shape[0]])
    return [(np.asarray(points) * factors, value, confidence)
            for points, value, confidence in lines]


def scan_elements(pdf_path: Path, page_index: int):
    """Return PDF2PPT text elements and separate image hints in PDF points."""
    with pymupdf.open(pdf_path) as doc:
        page = doc[page_index]
        width, height = page.rect.width, page.rect.height
        zoom = min(2.0, 2100 / max(width, height))
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    lines = _recognize(rgb)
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
        return [], []
    merged = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    contours, _ = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    regions = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        area = w*h / ink.size
        if 0.005 <= area <= 0.72 and cv2.contourArea(contour) > w*h*0.25:
            regions.append({"bbox_pt": [k/zoom for k in (x, y, x+w, y+h)]})
    return text, regions

