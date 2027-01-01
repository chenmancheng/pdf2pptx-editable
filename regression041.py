"""Re-run OCR independently of rendering, then verify cached inputs."""
import csv
import hashlib
import json
import sys
from time import monotonic

from regression031 import NAMES, PDF
from pathlib import Path

ROOT = Path("examples/release041")
CACHE = ROOT / "ocr"


def digest(source):
    return hashlib.sha256(source.read_bytes()).hexdigest()


def recognize():
    sys.path.insert(0, ".upenv")
    import cv2
    from ocr_local import scan_elements
    cv2.setNumThreads(1)
    CACHE.mkdir(exist_ok=True, parents=True)
    for name, pages in NAMES.items():
        source = PDF / (name + ".pdf")
        start = monotonic()
        lines = [scan_elements(source, n) for n in range(pages)]
        (CACHE / (name + ".json")).write_text(json.dumps({
            "hash": digest(source), "seconds": monotonic() - start, "pages": lines
        }, ensure_ascii=False), encoding="utf8")
        print(name, len(lines), round(monotonic() - start, 2), flush=True)




def generate():
    from unittest.mock import patch
    from app import object_summary
    from upstream import convert
    sys.path.insert(0, ".upenv")
    with (ROOT / "conversion.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["file", "pages", "text", "pictures", "flat", "ocr_s", "render_s", "bytes"])
        for i, (name, count) in enumerate(NAMES.items(), 1):
            source = PDF / (name + ".pdf")
            data = json.loads((CACHE / (name + ".json")).read_text(encoding="utf8"))
            assert data["hash"] == digest(source) and len(data["pages"]) == count
            start = monotonic()
            temp = ROOT / f"{i}.part"
            with patch("ocr_local.scan_elements", side_effect=lambda _, n: data["pages"][n]):
                convert(source, temp, editing=True)
            summary = object_summary(temp.read_bytes())
            assert int(summary["X-Pages"]) == count
            row = [name, count, summary["X-Text-Boxes"], summary["X-Pictures"],
                   summary["X-No-Picture-Pages"], round(data["seconds"], 2),
                   round(monotonic() - start, 2), temp.stat().st_size]
            temp.replace(ROOT / f"{i}.pptx")
            writer.writerow(row)
            f.flush()
            print(row, flush=True)


def audit():
    from audit_office040 import audit_office
    from audit_pages040 import audit as pages
    audit_office(ROOT)
    pages(ROOT)
    with (ROOT.parent / "release040/pages.csv").open(encoding="utf-8-sig") as f:
        old = list(csv.DictReader(f))
    with (ROOT / "pages.csv").open(encoding="utf-8-sig") as f:
        new = list(csv.DictReader(f))
    assert len(old) == len(new) == 81
    for a,b in zip(old,new):
        assert all(a[k] == b[k] for k in ("file","page","text"))
        if any(a[k] != b[k] for k in ("pictures","pdf_ppt","pdf_wps")):
            print(b["file"], b["page"], a["pictures"], b["pictures"],
                  [round(float(b[k])-float(a[k]), 4) for k in ("pdf_ppt","pdf_wps")])


if __name__ == "__main__":
    {"ocr": recognize, "generate": generate, "audit": audit}[sys.argv[1]]()
