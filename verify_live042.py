"""Verify local HTTP outputs against the six dual-editor test files."""
from pathlib import Path
import subprocess
from zipfile import ZipFile
from io import BytesIO
from pptx import Presentation
from preview040 import PreviewDeck


def check():
    root = Path("examples/release042")
    for i in range(1, 7):
        folder = "new" if i <= 3 else "alt"
        source = root / f"{i}.pdf"
        output = subprocess.run(
            ["curl.exe", "-fsS", "-F", f"file=@{source}",
             "http://127.0.0.1:8774/convert?editing=true"],
            check=True, capture_output=True).stdout
        with ZipFile(BytesIO(output)) as live, ZipFile(root/folder/f"{i}.pptx") as checked:
            assert set(live.namelist()) == set(checked.namelist())
            assert all(live.read(n) == checked.read(n) for n in live.namelist()
                       if n.startswith("ppt/")), i
        preview = PreviewDeck(output)
        for n in range(1, len(preview)+1):
            assert preview.render(n)[0].startswith(b"\x89PNG")
        print(i, len(preview), "matched", flush=True)


if __name__ == "__main__":
    check()
