"""Compare strong source edges still present on the background in OCR regions."""
import csv
import gc
from io import BytesIO
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from pptx import Presentation


def score(folder):
    rows = []
    for path in sorted(folder.glob("*.pptx")):
        deck = Presentation(path)
        for i, slide in enumerate(deck.slides, 1):
            page = folder.parent / "editppt" / path.stem / "pages" / f"page_{i:03}"
            with Image.open(page / "source.png") as src:
                original = np.asarray(src.convert("L"), dtype=np.int16)
            h, w = original.shape
            with Image.open(BytesIO(slide.shapes[0].image.blob)) as bg:
                clean = np.asarray(bg.convert("L").resize((w, h)), dtype=np.int16)
            lines, _ = json.loads((folder.parent / "real" / f"{path.stem}-{i}.json").read_text(encoding="utf8"))
            mask = np.zeros((h,w), dtype=bool)
            for line in lines:
                x,y,r,b = [round(v * 90/72) for v in line["bbox_pt"]]
                mask[max(0,y):b,max(0,x):r] = True
            edges = hits = 0
            for axis in (0,1):
                before = np.diff(original, axis=axis)
                after = np.diff(clean, axis=axis)
                strong = (np.abs(before)>45) & mask[:before.shape[0],:before.shape[1]]
                edges += int(strong.sum())
                hits += int((strong & (np.abs(before-after)<20)).sum())
            rows.append([path.stem, i, hits, edges])
        del deck, slide
        gc.collect()
    with (folder/"edges.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["文件","页码","保留强边缘","原稿强边缘"])
        writer.writerows(rows)
    print(folder,len(rows),sum(row[2] for row in rows)/sum(row[3] for row in rows),flush=True)


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        score(Path(arg))
