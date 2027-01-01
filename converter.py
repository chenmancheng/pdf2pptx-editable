"""Rebuild native PDF text lines and embedded images as PowerPoint objects."""

from io import BytesIO

import pymupdf
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.util import Pt
from native042 import layers, editing_space


class ScanRequired(ValueError):
    """This document needs an OCR pass."""


def _image_stream(block):
    raw = block["image"]
    mask = block.get("mask")
    if not mask and block["ext"] in {"jpeg", "jpg", "png"}:
        return BytesIO(raw)
    pix = pymupdf.Pixmap(raw)
    if pix.colorspace and pix.colorspace.n > 3:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    if mask:
        pix = pymupdf.Pixmap(pymupdf.Pixmap(pix, 0), pymupdf.Pixmap(mask))
    return BytesIO(pix.tobytes("png"))


def _add_line(slide, line, bounds, scale):
    if not any(span["text"].strip() for span in line["spans"]):
        return
    shape = slide.shapes.add_textbox(*bounds)
    frame = shape.text_frame
    frame.margin_left = frame.margin_right = 0
    frame.margin_top = frame.margin_bottom = 0
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.word_wrap = False
    paragraph = frame.paragraphs[0]
    for span in line["spans"]:
        run = paragraph.add_run()
        run.text = span["text"]
        font = run.font
        name = span["font"].split("+")[-1]
        font.name = {"Helvetica": "Arial", "Times-Roman": "Times New Roman",
                     "SimSun": "宋体", "STSong-Light": "宋体"}.get(name, name)
        font.size = Pt(min(4000, max(1, span["size"] * scale)))
        font.bold = bool(span["flags"] & pymupdf.TEXT_FONT_BOLD)
        font.italic = bool(span["flags"] & pymupdf.TEXT_FONT_ITALIC)
        font.color.rgb = RGBColor.from_string(f'{span["color"]:06X}')
    return shape


def _add_page(deck, page, width, height, editing=False):
    area = page.rect
    scale = min(width / area.width, height / area.height)
    dx = (width - area.width * scale) / 2
    dy = (height - area.height * scale) / 2

    def bounds(item):
        rect = pymupdf.Rect(item["bbox"]) * page.rotation_matrix
        return (Pt(dx + rect.x0 * scale), Pt(dy + rect.y0 * scale),
                Pt(max(0.1, rect.width * scale)), Pt(max(0.1, rect.height * scale)))

    if not page.get_text("text").strip():
        raise ScanRequired(f"第 {page.number + 1} 页没有可提取文字，暂不支持扫描件或纯图片页。")
    blocks = page.get_text("dict")["blocks"]
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    artwork = layers(page, blocks) if editing else None
    if artwork:
        for item, png in artwork:
            slide.shapes.add_picture(BytesIO(png), *bounds(item))
    else:
        for block in blocks:
            if block["type"] == 1:
                slide.shapes.add_picture(_image_stream(block), *bounds(block))
    lines = [line for block in blocks if block["type"] == 0 for line in block["lines"]]
    for line in lines:
        shape = _add_line(slide, line, bounds(line), scale)
        if shape and editing and not page.rotation and len(lines) < 1500:
            editing_space(lines, shape, line, area, scale)


def convert(data: bytes, editing=False) -> bytes:
    """Convert one PDF to PPTX in memory. Reject unsupported input."""
    if not data or b"%PDF-" not in data[:1024]:
        raise ValueError("请选择有效的 PDF 文件。")
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except (RuntimeError, ValueError, pymupdf.FileDataError) as exc:
        raise ValueError("无法读取 PDF，请检查文件是否损坏。") from exc
    with doc:
        if doc.needs_pass:
            raise ValueError("请先解除 PDF 密码保护。")
        if not 1 <= len(doc) <= 50:
            raise ValueError("PDF 页数须为 1 至 50 页。")
        deck = Presentation()
        # A presentation has one canvas size. Fit subsequent pages without stretching.
        first = doc[0].rect
        factor = min(4032 / max(first.width, first.height),
                     max(1, 72 / min(first.width, first.height)))
        width, height = first.width * factor, first.height * factor
        if min(width, height) < 72:
            raise ValueError("页面宽高比超出 PowerPoint 支持范围。")
        deck.slide_width, deck.slide_height = Pt(width), Pt(height)
        for page in doc:
            _add_page(deck, page, width, height, editing)
    output = BytesIO()
    deck._element.set("autoCompressPictures", "0")
    deck.save(output)
    return output.getvalue()
