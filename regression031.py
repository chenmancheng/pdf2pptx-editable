"""Convert the four verified PDFs and compare their Office exports page by page."""
import argparse
import csv
import gc
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

BASE = Path("examples/release")
OUT = Path("examples/v031")
CACHE = Path("examples/real")
PDF = Path("../小红书虚拟资料项目")
NAMES = {"小鳄鱼刷牙记": 12, "冬天的小秘密": 12, "幼儿冬季健康指南": 12, "中班": 45}
KEYS = {(name, n) for name, count in NAMES.items() for n in range(1, count+1)}


def cached(source, index):
    return json.loads((CACHE / f"{source.stem}-{index+1}.json").read_text(encoding="utf8"))


def convert(names, output):
    sys.path.insert(0, ".upenv")
    import upstream
    with patch("ocr_local.scan_elements", cached):
        for name in names:
            print(name, flush=True)
            upstream.convert(PDF / f"{name}.pdf", output / f"{name}.pptx")
            gc.collect()


def read(folder, filename, keys):
    with (folder / filename).open(encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        next(reader)
        rows = {(name, int(n)): list(map(float, fields)) for name,n,*fields in reader}
    if not keys <= rows.keys():
        raise ValueError(f"Unexpected page set in {folder / filename}")
    return {key: rows[key] for key in keys}


def report(baseline, output, names):
    keys = {key for key in KEYS if key[0] in names}
    data = []
    for folder in (baseline, output):
        metrics = read(folder, "compare.csv", keys)
        edges = read(folder, "edges.csv", keys)
        data.append({k: metrics[k] + edges[k] for k in keys})
        print(folder, "MAE", sum(v[0] for v in metrics.values()) / len(keys),
              "texts", sum(v[1] for v in metrics.values()),
              "pictures", sum(v[2] for v in metrics.values()),
              "picture pages", sum(v[2]>0 for v in metrics.values()),
              "edge ratio", sum(v[0] for v in edges.values()) / sum(v[1] for v in edges.values()))
    with (output / "regression.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        fields = ["MAE", "文本框", "非整页图", "底图", "保留强边缘", "原稿强边缘"]
        writer.writerow(["文件","页码"] + [v+s for v in ("旧","新") for s in fields]
                        + ["MAE变化","文本框变化","独立图变化","保留强边缘变化"])
        for key in sorted(keys):
            a,b = [d[key] for d in data]
            writer.writerow([*key,*a,*b,*[round(b[j]-a[j],4) for j in (0,1,2,4)]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=["full","convert","audit","report"], default="full")
    parser.add_argument("--file", choices=NAMES, action="append",
                        help="Restrict the regression report to selected files.")
    parser.add_argument("--baseline", type=Path, default=BASE)
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    stage = args.stage
    if args.output.resolve() == args.baseline.resolve():
        parser.error("Output must be separate from the baseline")
    args.output.mkdir(parents=True, exist_ok=True)
    if stage in ("full","convert"):
        convert(args.file or NAMES, args.output)
    if stage in ("full","audit"):
        for script in ("compare.py", "residuals.py"):
            subprocess.run([sys.executable, "-X", "utf8", script, str(args.output)], check=True)
    if stage != "convert":
        report(args.baseline, args.output, args.file or NAMES)
