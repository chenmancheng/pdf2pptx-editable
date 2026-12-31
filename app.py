"""Local-only PDF conversion service."""
import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware

from converter import ScanRequired, convert

app = FastAPI(docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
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
            raise HTTPException(500, "本地 PDF2PPT 转换失败，请检查引擎安装或更换文件。")
        return target.read_bytes()


@app.post("/convert")
def export(file: UploadFile):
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
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, "转换失败，请检查 PDF 中的图片或字体。") from exc
    return Response(
        output,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": "attachment; filename=slides.pptx",
                 "Cache-Control": "no-store", "X-Engine": engine},
    )
