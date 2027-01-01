"""Local approximation of picture and text layers in decks produced by this app.

This renderer never invokes Office, resolves linked media or runs macros.
One PreviewDeck may be reused serially for the lifetime of one conversion.
"""
from functools import lru_cache
from io import BytesIO
from zipfile import ZipFile

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.enum.dml import MSO_COLOR_TYPE
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN


@lru_cache(maxsize=32)
def _font(name, size, bold):
    # Map only known names. Never accept a filesystem path from the document.
    face = {
        "宋体": "simsun.ttc", "SimSun": "simsun.ttc",
        "Arial": "arialbd.ttf" if bold else "arial.ttf",
        "Times New Roman": "timesbd.ttf" if bold else "times.ttf",
    }.get(name, "msyhbd.ttc" if bold else "msyh.ttc")
    for file in (face, "msyh.ttc", "NotoSansCJK-Regular.ttc", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(file, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def _leaves(shapes, sx, sy, ox=0, oy=0, depth=0):
    if depth > 8:
        raise ValueError("组合层数过多。")
    for obj in shapes:
        x, y = ox + obj.left * sx, oy + obj.top * sy
        width, height = obj.width * sx, obj.height * sy
        if obj.shape_type == MSO_SHAPE_TYPE.GROUP:
            transform = obj._element.xfrm
            dx = width / (transform.chExt.cx or 1)
            dy = height / (transform.chExt.cy or 1)
            yield from _leaves(obj.shapes, dx, dy, x - dx * transform.chOff.x,
                               y - dy * transform.chOff.y, depth + 1)
        else:
            yield obj, x, y, width, height, sx, sy


def _draw_text(canvas, obj, box, sx, sy, warnings):
    x, y, w, h = box
    frame = obj.text_frame
    left, right = frame.margin_left * sx, w - frame.margin_right * sx
    top, bottom = frame.margin_top * sy, h - frame.margin_bottom * sy
    lines = []
    for para in frame.paragraphs:
        # python-pptx stores explicit soft breaks outside the runs.
        runs = para.runs
        # RAQM expects one line at a time, even for line breaks inside a run.
        spans = [(para.text, runs[0].font)] if "\v" in para.text and runs else [
            (r.text, r.font) for r in runs]
        fragments = [[]]
        for value, font in spans:
            normalized = value.replace("\r\n", "\n").replace("\r", "\n").replace("\v", "\n")
            for index, part in enumerate(normalized.split("\n")):
                if index:
                    fragments.append([])
                if part:
                    fragments[-1].append((part, font))
        for fragment in fragments:
            pieces, length, line_height = [], 0, 0
            for text, fmt in fragment:
                size = round((fmt.size or 18 * 12700) * sy)
                if size > 256 or len(text) > 2048:
                    raise ValueError("文字超出预览限制。")
                face = _font(fmt.name, max(1, size), bool(fmt.bold))
                color = tuple(fmt.color.rgb) if fmt.color.type == MSO_COLOR_TYPE.RGB else (0, 0, 0)
                advance = face.getlength(text)
                pieces.append((text, face, color, advance))
                length += advance
                line_height = max(line_height, 1.2 * size)
            lines.append((para.alignment, pieces, length, line_height or 18 * 12700 * sy))
    if (frame._txBody.bodyPr.get("vert") == "eaVert" and not obj.rotation
            and len(lines) == 1 and len(lines[0][1]) == 1):
        text, face, color, _ = lines[0][1][0]
        if text:
            step = (bottom - top) / len(text)
            if min(step, right - left) + 2 < face.size:
                warnings.add("竖排文字可能超出文本框，请检查字号。")
            draw = ImageDraw.Draw(canvas)
            for i, char in enumerate(text):
                draw.text((x + (left + right) / 2, y + top + (i + .5) * step),
                          char, font=face, fill=color, anchor="mm")
        return
    total = sum(line[3] for line in lines)
    widest = max(line[2] for line in lines)
    if widest > right - left + 2 or total > bottom - top + 2:
        warnings.add("文字可能超出文本框，请检查字号和换行。")
    elif widest * 1.2 > right - left:
        warnings.add("部分文本框横向余量不足两成，改长后请检查排版。")
    if frame.vertical_anchor == MSO_ANCHOR.MIDDLE:
        top = (top + bottom - total) / 2
    elif frame.vertical_anchor == MSO_ANCHOR.BOTTOM:
        top = bottom - total
    if obj.rotation:
        layer = Image.new("RGBA", (max(1, round(w)), max(1, round(h))))
        draw = ImageDraw.Draw(layer)
        ox = oy = 0
    else:
        draw = ImageDraw.Draw(canvas)
        ox, oy = x, y
    for align, pieces, length, line_height in lines:
        pos = left
        if align == PP_ALIGN.CENTER:
            pos = (left + right - length) / 2
        elif align == PP_ALIGN.RIGHT:
            pos = right - length
        for text, face, color, advance in pieces:
            draw.text((ox + pos, oy + top + line_height / 2), text,
                      fill=color, font=face, anchor="lm")
            pos += advance
        top += line_height
    if obj.rotation:
        layer = layer.rotate(-obj.rotation, resample=Image.Resampling.BICUBIC, expand=True)
        canvas.paste(layer, (round(x + (w - layer.width) / 2),
                             round(y + (h - layer.height) / 2)), layer)


class PreviewDeck:
    def __init__(self, data: bytes):
        with ZipFile(BytesIO(data)) as archive:
            parts = archive.infolist()
            if len(parts) > 5000 or sum(i.file_size for i in parts) > 240 * 1024**2:
                raise ValueError("预览文件过大。")
        self.deck = Presentation(BytesIO(data))

    def __len__(self):
        return len(self.deck.slides)

    def render(self, page: int) -> tuple[bytes, list[str]]:
        if not 1 <= page <= len(self):
            raise ValueError("页码超出范围。")
        slide = self.deck.slides[page - 1]
        width, height = self.deck.slide_width, self.deck.slide_height
        edge = 1280
        if len(slide.shapes):
            first = slide.shapes[0]
            if (first.shape_type == MSO_SHAPE_TYPE.PICTURE
                    and first.width >= width * .95 and first.height >= height * .95):
                with Image.open(BytesIO(first.image.blob)) as original:
                    edge = max(edge, min(2048, max(original.size)))
        scale = edge / max(width, height)
        canvas = Image.new("RGB", (max(1, round(width * scale)), max(1, round(height * scale))), "white")
        warnings = set()
        pictures = texts = pixels = characters = 0
        headings = []
        for index, (obj, x, y, w, h, sx, sy) in enumerate(_leaves(slide.shapes, scale, scale)):
            if index >= 1000 or max(w, h) > 3072:
                raise ValueError("当前页面过于复杂。")
            if x < -2 or y < -2 or x + w > canvas.width + 2 or y + h > canvas.height + 2:
                warnings.add("部分对象超出页面边界，请检查是否被裁切。")
            if obj.shape_type == MSO_SHAPE_TYPE.PICTURE:
                if w < canvas.width * .95 or h < canvas.height * .95:
                    pictures += 1
                with Image.open(BytesIO(obj.image.blob)) as image:
                    pixels += image.width * image.height
                    if pixels > 40_000_000:
                        raise ValueError("图片像素超出预览限制。")
                    layer = image.convert("RGBA").resize((max(1, round(w)), max(1, round(h))),
                                                         Image.Resampling.LANCZOS)
                    canvas.paste(layer, (round(x), round(y)), layer)
            elif obj.has_text_frame and obj.text.strip():
                characters += len(obj.text)
                if characters > 13000:
                    raise ValueError("文字超出预览限制。")
                texts += 1
                if y < canvas.height * .2:
                    headings.append((x, y, w, h))
                _draw_text(canvas, obj, (x, y, w, h), sx, sy, warnings)
            else:
                warnings.add("存在预览未显示的对象，请在办公软件中核对。")
        for x, y, w, h in headings:
            if w > canvas.width * .75:
                warnings.add("顶部文字框较宽，加长标题后请检查背景装饰是否遮挡文字。")
            if w > canvas.width * .35 and any(
                0 <= nx - (x + w) < canvas.width * .01 and ny < y + h and ny + nh > y
                for nx, ny, _, nh in headings
            ):
                warnings.add("顶部文字框靠近右侧文字，加长后请检查间距。")
        if not pictures:
            warnings.add("未检测到非整页图片。")
        if not texts:
            warnings.add("未检测到可编辑文字。")
        stream = BytesIO()
        canvas.save(stream, "PNG", compress_level=2)
        return stream.getvalue(), sorted(warnings)


def preview(data: bytes, page: int) -> tuple[bytes, list[str]]:
    return PreviewDeck(data).render(page)
