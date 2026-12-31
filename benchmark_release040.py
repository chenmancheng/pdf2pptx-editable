"""Compare two fresh FastAPI export processes locally. Requires psutil."""
import csv
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path
import psutil
from release040 import ROOT, SOURCES

RUN = """
from io import BytesIO
from pathlib import Path
from fastapi import UploadFile
import app, sys
response=app.export(UploadFile(BytesIO(Path(sys.argv[1]).read_bytes())),editing=True)
print(*(response.headers['x-'+k] for k in ('pages','text-boxes','pictures')),len(response.body))
"""

def measure(folder, pdf):
    start = time.monotonic()
    proc = sp.Popen([sys.executable, "-X", "utf8", "-c", RUN, str(pdf)],
                    stdout=sp.PIPE, cwd=folder, text=True)
    parent = psutil.Process(proc.pid)
    peak = 0
    while proc.poll() is None:
        rss = 0
        try:
            for task in [parent, *parent.children(recursive=True)]:
                rss += task.memory_info().rss
        except psutil.NoSuchProcess:
            pass
        peak = max(peak, rss)
        time.sleep(.3)
    if proc.returncode:
        raise RuntimeError("conversion failed")
    return [round(time.monotonic()-start,2),round(peak/2**20,1),*proc.stdout.read().split()]

if __name__ == "__main__":
    base = Path.cwd()
    with tempfile.TemporaryDirectory() as tmp, (ROOT / "performance.csv").open(
            "x", newline="", encoding="utf-8-sig") as stream:
        rc = Path(tmp)
        for name in sp.check_output(["git","ls-tree","--name-only","e97fec9"],text=True).splitlines():
            if name.endswith(".py"):
                code = sp.check_output(["git","show","e97fec9:"+name]).decode("utf8")
                if name in ("illustrated.py","upstream.py"):
                    code = code.replace("Path(__file__).resolve().parent","Path("+repr(str(base))+")")
                (rc/name).write_text(code,encoding="utf8")
        writer = csv.writer(stream)
        writer.writerow(["document","version","seconds","peak_tree_MiB","pages","text","pictures","bytes"])
        for index in (1,4):
            pdf=base.parent/"小红书虚拟资料项目"/(SOURCES[index-1]+".pdf")
            for version,path in (("rc3",rc),("release",base)):
                row=[index,version,*measure(path,pdf)]
                print(row,flush=True)
                writer.writerow(row)
                stream.flush()
