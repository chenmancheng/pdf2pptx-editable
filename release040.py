"""Exercise the local release service using the four real PDFs."""
import csv
from pathlib import Path
from subprocess import run
from time import monotonic
from email.parser import Parser

SOURCES = ("小鳄鱼刷牙记", "冬天的小秘密", "幼儿冬季健康指南", "中班")
ROOT = Path("examples/release040")
BASE = "http://127.0.0.1:8772"


def submit(index, name):
    pdf = Path("../小红书虚拟资料项目") / (name + ".pdf")
    target = ROOT / f"{index}.pptx"
    if target.exists():
        raise FileExistsError(target)
    temp = target.with_suffix(".part")
    started = monotonic()
    raw = run(["curl.exe", "-fsS", "--max-time", "690", "-D", "-", "-F", f"file=@{pdf}",
               BASE + "/convert?editing=true", "-o", str(temp)], check=True, capture_output=True)
    headers = Parser().parsestr(raw.stdout.decode().split("HTTP/1.1 200 OK\r\n")[-1])
    pages = int(headers["X-Pages"])
    assert pages == (45 if index == 4 else 12)
    elapsed = round(monotonic() - started, 2)
    temp.rename(target)
    return [name, pages, headers["X-Text-Boxes"], headers["X-Pictures"],
            headers["X-No-Picture-Pages"], headers["X-Elapsed-Ms"], elapsed, target.stat().st_size]


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / "conversion.csv").open("x", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["file", "pages", "text", "pictures", "flat", "server_ms", "seconds", "bytes"])
        for i, name in enumerate(SOURCES, 1):
            row = submit(i, name)
            writer.writerow(row)
            f.flush()
            print(row, flush=True)
