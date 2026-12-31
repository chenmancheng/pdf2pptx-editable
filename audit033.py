"""Check downloaded layers, OCR strings and image bytes against local references."""
import csv
import hashlib
from pathlib import Path
import sys
from zipfile import ZipFile

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE as Type
from app import leaf_shapes

def pages(path):
    with ZipFile(path) as archive:
        assert archive.testzip() is None
    result = []
    deck = Presentation(path)
    for slide in deck.slides:
        leaves = list(leaf_shapes(slide.shapes))
        texts = sorted(o.text for o in leaves if o.has_text_frame and o.text.strip())
        pictures = [(o.left,o.top,o.width,o.height,hashlib.sha256(o.image.blob).digest())
                    for o in leaves if o.shape_type == Type.PICTURE]
        groups = sum(o.shape_type == Type.GROUP for o in slide.shapes)
        result.append((texts,pictures,groups))
    return result

if __name__ == "__main__":
    root = Path("examples")
    old, new, web = [pages(root / folder / "中班.pptx")
                     for folder in ("v032-verified","v033-final",sys.argv[1])]
    assert len(old)==len(new)==len(web)==45
    with (root/sys.argv[1]/"audit.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["页码","文字内容与032一致","图片及位置与032一致","组合","网页与候选文字图片位置组合数一致"])
        for i,(a,b,c) in enumerate(zip(old,new,web,strict=True),1):
            writer.writerow([i,a[0]==b[0],a[1]==b[1],b[2],b==c])
    print("Text changes", [i for i,(a,b) in enumerate(zip(old,new),1) if a[0]!=b[0]])
    print("Image changes", [i for i,(a,b) in enumerate(zip(old,new),1) if a[1]!=b[1]])
    print("HTTP differences", [i for i,(b,c) in enumerate(zip(new,web),1) if b!=c])
    assert new==web
