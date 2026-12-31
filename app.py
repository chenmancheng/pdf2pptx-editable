"""Local-only PDF conversion service."""
import logging
import subprocess
from io import BytesIO
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware

from title_fit import repair
from edit_room import reserve
from converter import ScanRequired, convert

app = FastAPI(version="0.4.0-rc.2", docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
logger = logging.getLogger(__name__)
MAX_BYTES = 20 * 1024 * 1024
# MuPDF must not process concurrent documents in different threads.
conversion_lock = Lock()


@app.get("/")
def home():
    return FileResponse(Path(__file__).parent / "web/index.html")


def segmented(data: bytes) -> bytes:
    root = Path(__file__).resolve().parent
    with TemporaryDirectory(prefix="slides-") as tmp:
        source = Path(tmp) / "input.pdf"
        target = Path(tmp) / "output.pptx"
        source.write_bytes(data)
        try:
            result = subprocess.run(
                [sys.executable, "-X", "utf8", str(root / "upstream.py"), str(source), str(target)],
                cwd=tmp, timeout=600, capture_output=True,
            )
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(504, "识别超过 10 分钟，请拆分文件后重试。") from exc
        if result.returncode == 2:
            raise HTTPException(422, "部分页面没有识别到文字，请移除空白页或使用更清晰的 PDF。")
        if result.returncode:
            logger.error("PDF2PPT exited with %s: %s", result.returncode,
                         result.stderr.decode("utf-8", errors="replace")[-4000:])
            raise HTTPException(500, "本地 PDF2PPT 转换失败，请检查引擎安装或更换文件。")
        return target.read_bytes()


def leaf_shapes(shapes):
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from leaf_shapes(shape.shapes)
        else:
            yield shape


def object_summary(data: bytes) -> dict[str, str]:
    deck = Presentation(BytesIO(data))
    text = pictures = 0
    flat = []
    for index, slide in enumerate(deck.slides, 1):
        count = 0
        for obj in leaf_shapes(slide.shapes):
            if obj.has_text_frame and obj.text.strip():
                text += 1
            if obj.shape_type == MSO_SHAPE_TYPE.PICTURE and (
                obj.width < deck.slide_width * .95 or obj.height < deck.slide_height * .95
            ):
                count += 1
        pictures += count
        if not count:
            flat.append(str(index))
    return {"X-Text-Boxes": str(text), "X-Pictures": str(pictures),
            "X-No-Picture-Pages": ",".join(flat), "X-Pages": str(len(deck.slides))}


@app.post("/convert")
def export(file: UploadFile, editing: bool = False):
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "文件超过 20 MB。")
    try:
        with conversion_lock:
            try:
                output = convert(data)
                engine = "native"
            except ScanRequired:
                output = segmented(data)
                engine = "pdf2ppt"
                if editing:
                    deck = Presentation(BytesIO(output))
                    for slide in deck.slides:
                        reserve(slide, deck.slide_width, deck.slide_height)
                    stream = BytesIO()
                    deck.save(stream)
                    output = stream.getvalue()
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, "转换失败，请检查 PDF 中的图片或字体。") from exc
    return Response(
        output,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": "attachment; filename=slides.pptx",
                 "Cache-Control": "no-store", "X-Engine": engine, **object_summary(output)},
    )


@app.post("/fit")
def fit_titles(file: UploadFile, pages: str = Form(...), scope: str = Form("title")):
    limit = 80 * 1024**2
    if not (file.filename or "").lower().endswith(".pptx"):
        raise HTTPException(422, "请选择 PPTX 文件。")
    if len(pages) > 2048 or not all(p.isdecimal() for p in pages.split(",")):
        raise HTTPException(422, "请输入用逗号分隔的页码。")
    with conversion_lock:
        data = file.file.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(413, "文件超过 80 MB。")
        try:
            output, count, review = repair(data, [int(p) for p in pages.split(",")], scope)
        except Exception as exc:
            raise HTTPException(422, "请检查页码范围，使用未加密的拆页 PPTX 副本。") from exc
    return Response(
        output,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": "attachment; filename=fitted.pptx",
                 "Cache-Control": "no-store", "X-Fitted": str(count),
                 "X-Review": ",".join(map(str, review))},
    )
