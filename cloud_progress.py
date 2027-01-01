"""Report scanned page progress to the parent via its private temporary directory."""
import os
from pathlib import Path


def report(stage, page, total):
    target = os.getenv("PILOT_PROGRESS")
    if target:
        path = Path(target)
        tmp = path.with_suffix(".part")
        tmp.write_text(f"{stage} {page} {total}")
        try:
            tmp.replace(path)
        except PermissionError:
            pass  # A concurrent Windows poll may briefly hold the file open.
