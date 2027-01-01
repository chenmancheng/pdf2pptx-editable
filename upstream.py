"""Run PDF2PPT in an isolated CLI process to avoid the web app's module name."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


def filter_scan(text, regions, height):
    # Large standalone digits amid a title are often decorative strokes.
    if any(len(t["text"]) >= 5 for t in text):
        text = [t for t in text if not (
            len(t["text"]) == 1 and t["text"].isdigit()
            and t["font_size_pt"] > height * 0.15
        )]
    def clear_of_text(region):
        x, y, r, b = region["bbox_pt"]
        for line in text:
            l, top, right, bottom = line["bbox_pt"]
            overlap = max(0, min(r, right)-max(x, l)) * max(0, min(b, bottom)-max(y, top))
            if overlap > 0.04 * (right-l) * (bottom-top):
                return False
        return True
    return text, [region for region in regions if clear_of_text(region)] if text else []


def scan_only_pages(source, editing=False):
    """Skip table and embedded image extraction for full-page illustrated scans."""
    import pymupdf
    with pymupdf.open(source) as doc:
        first = doc[0].rect
        if first.width <= first.height or first.width < (500 if editing else 1000):
            return None
        pages = []
        for page in doc:
            if page.rect != first or page.rotation or page.get_text("text").strip():
                return None
            if first.width < 1000 and not any(
                pymupdf.Rect(im["bbox"]).contains(page.rect) for im in page.get_image_info()
            ):
                return None
            pages.append(dict(has_text_layer=False, page_width_pt=first.width,
                              page_height_pt=first.height))
        return {"pages": pages}


def convert(source: Path, output: Path, editing=False) -> None:
    root = Path(__file__).resolve().parent
    sys.path[:0] = [str(root / "vendor/PDF2PPT/api"), str(root / ".upenv")]
    import cv2

    # Each conversion already runs in a separate process.
    cv2.setNumThreads(1)
    with TemporaryDirectory(prefix="pdf2ppt-") as artifacts:
        pages = scan_only_pages(source, editing)
        full_scan = pages is not None
        if pages is None:
            from app.convert.pdf_parser import parse_pdf_to_ir
            pages = parse_pdf_to_ir(source.resolve(), artifacts)
        for index, page in enumerate(pages["pages"]):
            from cloud_progress import report
            report("ocr", index + 1, len(pages["pages"]))
            if not page["has_text_layer"]:
                from ocr_local import scan_elements
                text, regions = scan_elements(source.resolve(), index)
                page["elements"], page["image_regions"] = filter_scan(
                    text, regions, page["page_height_pt"]
                )
        if full_scan or all(not page["has_text_layer"] and page["page_width_pt"] >= 1000
               and page["page_width_pt"] == pages["pages"][0]["page_width_pt"]
               and page["page_height_pt"] == pages["pages"][0]["page_height_pt"]
               and page["page_width_pt"] > page["page_height_pt"] for page in pages["pages"]):
            from illustrated import render
            return render(source, pages["pages"], output, editing=editing)
        from app.convert.pptx.generator import generate_pptx_from_ir
        # Cap the long edge on unusually large scans, e.g. posters.
        longest = max(max(p["page_width_pt"], p["page_height_pt"]) for p in pages["pages"])
        dpi = max(1, min(200, int(4096 * 72 / longest)))
        generate_pptx_from_ir(
            pages, output.resolve(), artifacts_dir=artifacts,
            scanned_render_dpi=dpi, text_erase_mode="fill",
            scanned_page_mode="segmented", export_final_preview_images=False,
        )
        if editing:
            from pptx import Presentation
            from edit_room import reserve
            deck = Presentation(output)
            for slide in deck.slides:
                reserve(slide, deck.slide_width, deck.slide_height)
            deck.save(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--editing", action="store_true")
    args = parser.parse_args()
    try:
        convert(args.source, args.output, args.editing)
    except ValueError as exc:
        if "未识别出可编辑文字" in str(exc):
            sys.exit(2)
        raise
