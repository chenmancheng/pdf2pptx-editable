"""Validate editor records and produce one before/after report for the pilot."""
import csv
from hashlib import sha256
from pathlib import Path

import pymupdf
from PIL import Image, ImageChops, ImageStat

ROOT = Path("examples/release042")


def records(file):
    with file.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def inspect(folder, number, office, source):
    path = ROOT / folder / str(number) / office
    meta, = records(path / "result.csv")
    deck = ROOT / folder / f"{number}.pptx"
    assert meta["InputSHA256"].lower() == sha256(deck.read_bytes()).hexdigest()
    edits = records(path / "edits.csv")
    assert meta["Reopened"] == "True" and (path / meta["Copy"]).exists()
    assert len(source) == len(edits) and meta["Verified"] == meta["TextPages"]
    for j, (page, edit) in enumerate(zip(source, edits, strict=True), 1):
        assert int(edit["Page"]) == j
        img = Image.open(path / f"{j}.png").convert("RGB")
        matrix = pymupdf.Matrix(img.width / page.rect.width, img.height / page.rect.height)
        px = page.get_pixmap(matrix=matrix)
        ref = Image.frombytes("RGB", (px.width, px.height), px.samples).resize(img.size)
        error = sum(ImageStat.Stat(ImageChops.difference(img, ref)).mean) / 3
        delta = None
        if edit["MovedID"]:
            moved = Image.open(path / f"moved-{j}.png").convert("RGB")
            delta = sum(ImageStat.Stat(ImageChops.difference(img, moved)).mean) / 3
        yield (round(error, 4), edit["Verified"], edit["AfterOutside"],
               round(delta, 4) if delta is not None else "")


def audit():
    columns = ["mae", "saved", "outside", "move_delta"]
    with (ROOT / "summary.csv").open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["doc", "office", "page"] +
                        [f"{v}_{k}" for v in ["before", "after"] for k in columns])
        for n in range(1, 7):
            with pymupdf.open(ROOT / f"{n}.pdf") as source:
                for office in ("ppt", "wps"):
                    before = list(inspect("base", n, office, source))
                    after = list(inspect("new" if n <= 3 else "alt", n, office, source))
                    for j, (a, b) in enumerate(zip(before, after, strict=True), 1):
                        writer.writerow([n, office, j, *a, *b])


if __name__ == "__main__":
    audit()
