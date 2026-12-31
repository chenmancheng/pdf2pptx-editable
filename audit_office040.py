"""Summarize verify_release040.ps1 results and compare all Office exports."""
import csv
from hashlib import sha256
from pathlib import Path

from PIL import Image

from visual040 import compare


def audit_office(root):
    results, comparisons = [], []
    for index, pages in enumerate((12, 12, 12, 45), 1):
        folder = root / str(index)
        checksum = sha256((root / f"{index}.pptx").read_bytes()).hexdigest().upper()
        for office in ("ppt", "wps"):
            with (folder / office / "result.csv").open(encoding="utf-8-sig", newline="") as stream:
                row, = csv.DictReader(stream)
            if (row["InputSHA256"] != checksum or int(row["Slides"]) != pages
                    or row["App"] != office or row["Reopened"] != "True"
                    or not (folder / office / row["Copy"]).is_file()):
                raise ValueError(f"Stale or invalid test results for {index} {office}")
            with (folder / office / "edits.csv").open(encoding="utf-8-sig", newline="") as stream:
                edits = list(csv.DictReader(stream))
            if len(edits) != int(row["CheckedEdits"]) or not all(
                item["Verified"] == "True" and item["Original"] != item["Edited"] for item in edits
            ):
                raise ValueError(f"Unverified edits for {index} {office}")
            results.append(row)
        for page in range(1, pages + 1):
            exports = []
            for office in ("ppt", "wps"):
                with Image.open(folder / office / f"{page}.png") as image:
                    if image.size != (1280, 720):
                        raise ValueError(f"Unexpected dimensions for {index} {page} {office}")
                    rgb = image.convert("RGB")
                    if all(low == high for low, high in rgb.getextrema()):
                        raise ValueError(f"Blank render for {index} {page} {office}")
                    exports.append(rgb)
            comparisons.append([index, page, *compare(*exports)])
    with (root / "office.csv").open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    with (root / "office-visual.csv").open("w", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(["document", "page", "cross_mae", "cross_pct32"])
        writer.writerows(comparisons)
    print("Verified edits", sum(int(row["CheckedEdits"]) for row in results))
    print("Compared pages", len(comparisons))
    print("Mean pixel error", sum(row[2] for row in comparisons) / len(comparisons))
    print("Largest differences", sorted(comparisons, key=lambda row: row[2], reverse=True)[:5])


if __name__ == "__main__":
    audit_office(Path("examples/release040"))
