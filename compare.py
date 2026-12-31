"""Render a local batch in PowerPoint, then audit page fidelity and editability."""
import argparse
import csv
import gc
import os
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image
import pymupdf
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE as Type


EXPORT = r"""
$ErrorActionPreference = 'Stop'
$office = New-Object -ComObject PowerPoint.Application
$deck = $office.Presentations.Open($env:AUDIT_FILE, -1, 0, 0)
try {
    foreach ($slide in $deck.Slides) {
        $name = '{0:D3}.png' -f $slide.SlideIndex
        $slide.Export((Join-Path $env:AUDIT_RENDER $name), 'PNG', 768, 432)
    }
} finally {
    $deck.Close()
}
"""


def objects(shapes):
    for shape in shapes:
        if shape.shape_type == Type.GROUP:
            yield from objects(shape.shapes)
        else:
            yield shape


def audit(deck_path, source_dir, rerender):
    folder = deck_path.parent / 'renders' / deck_path.stem
    folder.mkdir(parents=True, exist_ok=True)
    deck = Presentation(deck_path)
    expected = [folder / f'{n+1:03}.png' for n in range(len(deck.slides))]
    if rerender or any(not p.exists() or p.stat().st_mtime < deck_path.stat().st_mtime for p in expected):
        subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', '-Command', EXPORT], check=True,
                       timeout=max(120, 6 * len(expected)),
                       env=dict(os.environ, AUDIT_FILE=str(deck_path.resolve()), AUDIT_RENDER=str(folder.resolve())))
    with pymupdf.open(source_dir / deck_path.with_suffix('.pdf').name) as doc:
        if len(doc) != len(deck.slides):
            raise ValueError(f'{deck_path.name} page count mismatch')
        for i, (pdf_page, slide, render) in enumerate(zip(doc, deck.slides, expected, strict=True), 1):
            scale = 768 / pdf_page.rect.width
            pix = pdf_page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
            source = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
            with Image.open(render) as png:
                source = source.resize(png.size, Image.Resampling.LANCZOS)
                mae = np.abs(np.asarray(png.convert('RGB'), dtype=np.int16) - np.asarray(source)).mean()
            text = pics = bg = 0
            for shape in objects(slide.shapes):
                if shape.has_text_frame and shape.text.strip():
                    text += 1
                if shape.shape_type == Type.PICTURE:
                    if shape.width >= deck.slide_width * .95 and shape.height >= deck.slide_height * .95:
                        bg += 1
                    else:
                        pics += 1
            yield [deck_path.stem, i, round(float(mae), 4), text, pics, bg]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--source', type=Path, default=Path('../小红书虚拟资料项目'))
    parser.add_argument('--rerender', action='store_true')
    args = parser.parse_args()
    all_rows = []
    for path in sorted(args.folder.glob('*.pptx')):
        if path.name.startswith('~$'):
            continue
        rows = list(audit(path, args.source, args.rerender))
        print(path.stem, len(rows), 'MAE', round(np.mean([r[2] for r in rows]), 3),
              'text pages', sum(r[3]>0 for r in rows), 'picture pages', sum(r[4]>0 for r in rows), flush=True)
        all_rows.extend(rows)
        gc.collect()
    if not all_rows:
        parser.error('no PPTX files')
    with (args.folder / 'compare.csv').open('w', newline='', encoding='utf-8-sig') as out:
        writer = csv.writer(out)
        writer.writerow(['文件', '页码', 'RGB平均绝对误差_0至255', '文本框', '非整页图片', '底图'])
        writer.writerows(all_rows)
    print('TOTAL', len(all_rows), 'MAE', round(np.mean([r[2] for r in all_rows]), 3),
          'text pages', sum(r[3]>0 for r in all_rows), 'picture pages', sum(r[4]>0 for r in all_rows))


if __name__ == '__main__':
    main()
