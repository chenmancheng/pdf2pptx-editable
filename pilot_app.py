"""Isolated pilot entry point with asynchronous conversion jobs."""
import os
import json
from time import time
import spool
import re
from urllib.parse import urlsplit
from base64 import b64encode
from contextlib import contextmanager
from time import monotonic
import logging
import subprocess
from io import BytesIO
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from threading import Lock, Timer
from concurrent.futures import ThreadPoolExecutor
from secrets import token_urlsafe, compare_digest
import base64

from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from title_fit import repair
from converter import ScanRequired, convert
from preview_store import PreviewStore

app = FastAPI(version="0.4.7", docs_url=None, redoc_url=None)
hosts = ["localhost", "127.0.0.1"]
public_host = os.getenv("PILOT_HOST", "").lower()
TUNNEL_SUFFIXES = ("trycloudflare.com", "pinggy.net", "pinggy-free.link", "pinggy.link", "pinggy.io")
if public_host:
    hosts.append(public_host)
    if any(public_host == s or public_host.endswith("." + s) for s in TUNNEL_SUFFIXES):
        # The provider may rotate the subdomain or base domain on reconnect.
        hosts.extend("*." + s for s in TUNNEL_SUFFIXES)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
logger = logging.getLogger(__name__)
MAX_BYTES = 100 * 1024 * 1024
# MuPDF must not process concurrent documents in different threads.
conversion_lock = Lock()
preview_lock = Lock()
previews = PreviewStore()


@app.middleware("http")
async def local_requests(request, call_next):
    if public_host or os.getenv("PILOT_PASSWORD"):
        password = os.getenv("PILOT_PASSWORD", "")
        expected = "Basic " + base64.b64encode(("pilot:" + password).encode()).decode()
        if not password or not compare_digest(request.headers.get("authorization", "").encode(), expected.encode()):
            return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Pilot"'})
    # Browser forms can send a multipart upload without a CORS preflight.
    if request.method == "POST":
        origin = request.headers.get("origin")
        hostname = (request.url.hostname or "").lower()
        if origin and urlsplit(origin).hostname != hostname:
            return JSONResponse({"detail": "请从本机拆页页面提交文件。"}, status_code=403)
        limit = {"/jobs": MAX_BYTES, "/convert": MAX_BYTES, "/fit": 80 * 1024**2}.get(request.url.path)
        length = request.headers.get("content-length", "")
        if limit and length.isdecimal() and (len(length) > 12 or int(length) > limit + 65536):
            return JSONResponse({"detail": f"文件超过 {limit // 1024**2} MB。"}, status_code=413)
        if limit and request.url.path != "/jobs" and conversion_lock.locked():
            return JSONResponse({"detail": "正在处理其他文件，请稍后重试。"},
                                status_code=503, headers={"Retry-After": "5"})
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/preview/{key}/{page}")
def slide_preview(key: str, page: int):
    headers = {"Cache-Control": "no-store"}
    with preview_lock:
        entry = previews.get(key)
        if entry is None:
            with job_lock:
                item = jobs.get(key, {})
                if item.get("headers"):
                    blob = spool.read(key)
                    if blob:
                        entry = (blob, int(item["headers"]["x-pages"]))
        if entry is None:
            raise HTTPException(410, "预览已过期，请重新转换。", headers=headers)
        data, pages = entry
        if not 1 <= page <= pages:
            raise HTTPException(404, "页码超出范围。", headers=headers)
        try:
            from preview040 import preview
            png, warnings = preview(data, page)
        except Exception as exc:
            raise HTTPException(422, "此页暂时无法预览，请下载后检查。", headers=headers) from exc
    return JSONResponse({"image": b64encode(png).decode("ascii"), "warnings": warnings},
                        headers=headers)


@app.get("/")
def home():
    page = Path(__file__).parent / "web/pilot.html"
    if os.getenv("PILOT_LOCAL") == "1":
        html = page.read_text(encoding="utf8").replace("云端内测版", "本地版").replace(
            "文件上传至内测主机处理", "文件在本机处理").replace("服务端 OCR", "本地 OCR")
        return Response(html, media_type="text/html")
    return FileResponse(page)


@contextmanager
def conversion_slot():
    if not conversion_lock.acquire(blocking=False):
        raise HTTPException(503, "正在处理其他文件，请稍后重试。", headers={"Retry-After": "5"})
    try:
        yield
    finally:
        conversion_lock.release()


class RestartInterrupted(Exception):
    """The process manager stopped the conversion subprocess."""


def segmented(data: bytes, editing=False, progress=None) -> bytes:
    root = Path(__file__).resolve().parent
    with TemporaryDirectory(prefix="slides-") as tmp:
        source = Path(tmp) / "input.pdf"
        target = Path(tmp) / "output.pptx"
        source.write_bytes(data)
        try:
            command = [sys.executable, "-X", "utf8", str(root / "upstream.py"), str(source), str(target)]
            if editing:
                command.append("--editing")
            result = subprocess.run(
                command,
                env=dict(os.environ, PILOT_COMPACT="1", PILOT_PROGRESS=progress or ""), cwd=tmp, timeout=600, capture_output=True,
            )
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(504, "识别超过 10 分钟，请拆分文件后重试。") from exc
        if progress and result.returncode == -15:
            raise RestartInterrupted()
        if result.returncode == 2:
            raise HTTPException(422, "部分页面没有识别到文字，请移除空白页或使用更清晰的 PDF。")
        if result.returncode:
            logger.error("PDF2PPT exited with status %s", result.returncode)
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
        raise HTTPException(413, "文件超过 100 MB。")
    return build_deck(data, editing)

def build_deck(data, editing, progress=None):
    started = monotonic()
    try:
        with conversion_slot():
            try:
                output = convert(data, editing=editing)
                engine = "native"
            except ScanRequired:
                output = segmented(data, editing, progress)
                engine = "pdf2ppt"
            summary = object_summary(output)
    except (HTTPException, RestartInterrupted):
        raise
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, "转换失败，请检查 PDF 中的图片或字体。") from exc
    return Response(
        output,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": "attachment; filename=slides.pptx",
                 "Cache-Control": "no-store", "X-Engine": engine, **summary,
                 "X-Elapsed-Ms": str(round((monotonic() - started) * 1000)),
                 **(previews.add(output, int(summary["X-Pages"])) if not progress else {})},
    )


@app.post("/fit")
def fit_titles(file: UploadFile, pages: str = Form(...), scope: str = Form("title")):
    limit = 80 * 1024**2
    if not (file.filename or "").lower().endswith(".pptx"):
        raise HTTPException(422, "请选择 PPTX 文件。")
    if len(pages) > 2048 or not all(p.isdecimal() for p in pages.split(",")):
        raise HTTPException(422, "请输入用逗号分隔的页码。")
    with conversion_slot():
        data = file.file.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(413, "文件超过 80 MB。")
        try:
            output, count, review = repair(data, [int(p) for p in pages.split(",")], scope)
            page_count = len(Presentation(BytesIO(output)).slides)
        except Exception as exc:
            raise HTTPException(422, "请检查页码范围，使用未加密的拆页 PPTX 副本。") from exc
    return Response(
        output,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": "attachment; filename=fitted.pptx",
                 "Cache-Control": "no-store", "X-Fitted": str(count),
                 "X-Review": ",".join(map(str, review)), **previews.add(output, page_count)},
    )



pool = ThreadPoolExecutor(max_workers=1)
jobs = {}
job_lock = Lock()
stats = dict(completed=0, failed=0, helpful=0, issues=0, downloads=0)


def expire(key):
    with job_lock:
        spool.remove(key)
        jobs.pop(key, None)


def schedule_expiry(key, expires):
    timer = Timer(max(0, expires-time()), expire, args=(key,))
    timer.daemon = True
    timer.start()


@app.on_event("startup")
def recover_jobs():
    with job_lock:
        for key, metadata, expires, size in spool.restore():
            if metadata:
                jobs[key] = dict(state="done", headers=json.loads(metadata), size=size)
                schedule_expiry(key, expires)
            else:
                jobs[key] = dict(state="queued", recovered=True)
                pool.submit(run_job, key)


def run_job(key):
    with job_lock:
        job = jobs[key]
        job["state"] = "running"
    try:
        data, editing, attempts = spool.begin(key)
        if attempts > 3:
            raise HTTPException(503, "多次恢复失败，请重新上传。")
        with TemporaryDirectory() as tmp:
            progress = Path(tmp) / "progress"
            job["progress"] = progress
            result = build_deck(data, editing, str(progress))
    except RestartInterrupted:
        # Let startup requeue the committed source. Do not mark it failed.
        return
    except HTTPException as exc:
        result = (exc.status_code, exc.detail)
    except Exception:
        logger.exception("Job failed")
        result = (500, "转换失败，请稍后重试。")
    expires = time() + spool.TTL
    try:
        if isinstance(result, tuple):
            spool.remove(key)
            update = dict(result=result)
        else:
            headers = dict(result.headers)
            headers["x-preview-id"] = key
            expires = spool.finish(key, result.body, headers)
            update = dict(headers=headers, size=len(result.body))
    except Exception:
        logger.exception("Cannot save job")
        update = dict(result=(500, "保存失败，请重试。"))
    with job_lock:
        job.update(state="done", **update)
        stats["failed" if "result" in update else "completed"] += 1
        logging.getLogger("uvicorn.error").info("Pilot totals %s", stats)
    schedule_expiry(key, expires)


@app.post("/jobs", status_code=202)
def submit(file: UploadFile, editing: bool = False):
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "文件超过 100 MB。")
    key = token_urlsafe(24)
    with job_lock:
        if sum(j["state"] != "done" for j in jobs.values()) >= 4:
            raise HTTPException(429, "队列已满，请稍后重试。")
        if len(jobs) >= 10:
            old = next(k for k,j in jobs.items() if j["state"] == "done")
            spool.remove(old)
            del jobs[old]
        spool.enqueue(key, data, editing)
        jobs[key] = dict(state="queued")
        pool.submit(run_job, key)
    return {"id": key}


@app.get("/jobs/{key}")
def poll(key: str, download: bool = False):
    headers = {"Cache-Control": "no-store"}
    with job_lock:
        job = jobs.get(key)
        if not job:
            raise HTTPException(410, "任务已过期，请重新转换。")
        result = job.get("result")
        if isinstance(result, tuple):
            raise HTTPException(*result)
        if job.get("headers"):
            if download:
                data = spool.read(key)
                if not data:
                    raise HTTPException(410, "任务已过期，请重新转换。")
                stats["downloads"] += 1
                logging.getLogger("uvicorn.error").info("Pilot totals %s", stats)
                return Response(data, headers=job["headers"])
            headers.update({k:v for k,v in job["headers"].items() if k.startswith("x-")})
            return JSONResponse({"ready": True, "bytes":job["size"]}, headers=headers)
        ahead = sum(j["state"] != "done" for j in list(jobs.values())[:list(jobs).index(key)])
        payload = dict(ready=False, stage=job["state"], ahead=ahead, recovered=job.get("recovered",False))
        path = job.get("progress")
    if path:
        try:
            stage, page, total = path.read_text().split()
            payload.update(stage=stage, page=int(page), total=int(total))
        except (OSError, ValueError):
            pass
    return JSONResponse(payload, headers=headers)


@app.post("/jobs/{key}/feedback")
def feedback(key: str, helpful: bool):
    with job_lock:
        job = jobs.get(key)
        if not job or not job.get("headers"):
            raise HTTPException(410, "任务不可用")
        if not job.get("rated"):
            stats["helpful" if helpful else "issues"] += 1
            job["rated"] = True
            logging.getLogger("uvicorn.error").info("Pilot totals %s", stats)
    return {"ok": True}
