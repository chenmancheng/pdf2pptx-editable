"""Compare RC3, RC2 and browser previews using the local 45-page regression set."""
import csv
from io import BytesIO
from pathlib import Path

from PIL import Image
from preview040 import PreviewDeck
from visual040 import compare


def audit(root):
    deck = PreviewDeck((root / "candidate.pptx").read_bytes())
    if len(deck) != 45:
        raise ValueError("Expected 45 slides")
    with (root / "visual.csv").open("w", newline="") as output, (
        root / "preview-quality.csv"
    ).open("w", newline="", encoding="utf-8-sig") as quality:
        visual = csv.writer(output)
        preview = csv.writer(quality)
        visual.writerow(["page", "ppt_mae", "ppt_pct32", "wps_mae", "wps_pct32",
                         "cross_mae", "cross_pct32"])
        preview.writerow(["page", "ppt_mae", "wps_mae", "warning"])
        for page in range(1, len(deck) + 1):
            before, after = [], []
            for office in ("ppt", "wps"):
                for images, folder in ((before, root.parent / "rc2" / (office + "-revised")),
                                       (after, root / office)):
                    with Image.open(folder / f"{page}.png") as img:
                        images.append(img.convert("RGB"))
            visual.writerow([page, *compare(before[0], after[0]), *compare(before[1], after[1]),
                             *compare(*after)])
            png, warnings = deck.render(page)
            with Image.open(BytesIO(png)) as img:
                preview.writerow([page, *(compare(img, other)[0] for other in after),
                                  " ".join(warnings)])


if __name__ == "__main__":
    audit(Path("examples/rc3"))
