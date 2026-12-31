"""Run PDF2PPT in an isolated CLI process to avoid the web app's module name."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


def convert(source: Path, output: Path) -> None:
    root = Path(__file__).resolve().parent
    sys.path[:0] = [str(root / "vendor/PDF2PPT/api"), str(root / ".upenv")]
    from app.convert.pdf_parser import parse_pdf_to_ir
    from app.convert.pptx.generator import generate_pptx_from_ir

    with TemporaryDirectory(prefix="pdf2ppt-") as artifacts:
        pages = parse_pdf_to_ir(source.resolve(), artifacts)
        for index, page in enumerate(pages["pages"]):
            if not page["has_text_layer"]:
                from ocr_local import scan_elements
                page["elements"], page["image_regions"] = scan_elements(source.resolve(), index)
        generate_pptx_from_ir(
            pages, output.resolve(), artifacts_dir=artifacts,
            scanned_page_mode="segmented", export_final_preview_images=False,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        convert(args.source, args.output)
    except ValueError as exc:
        if "未识别出可编辑文字" in str(exc):
            sys.exit(2)
        raise

