"""Check source, preview, both editors and persisted edits for every release page."""
import csv
from io import BytesIO
from zipfile import ZipFile
from collections import Counter
from xml.etree import ElementTree as ET

from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE as Shape
import pymupdf
from app import leaf_shapes
from preview040 import PreviewDeck
from pathlib import Path
from release040 import ROOT, SOURCES
from visual040 import compare


def audit(ROOT=ROOT):
    with (ROOT/'conversion.csv').open(encoding='utf-8-sig') as f:
        conversions = list(csv.DictReader(f))
    rows = []
    for i, (name, meta) in enumerate(zip(SOURCES,conversions,strict=True),1):
        path = ROOT/f'{i}.pptx'
        assert name == meta['file'] and path.stat().st_size == int(meta['bytes'])
        with ZipFile(path) as z:
            assert z.testzip() is None
        deck = Presentation(path)
        preview = PreviewDeck(path.read_bytes())
        count = len(deck.slides)
        assert count == len(preview) == int(meta['pages'])
        gallery = Image.new('RGB',(3*320,180*count))
        for office in ('ppt','wps'):
            directory = ROOT/str(i)/office
            with (directory/'result.csv').open(encoding='utf-8-sig') as f:
                result, = csv.DictReader(f)
            with (directory/'edits.csv').open(encoding='utf-8-sig') as f:
                edits = list(csv.DictReader(f))
            assert sorted(int(e['Page']) for e in edits) == list(range(1,count+1))
            with ZipFile(directory/result['Copy']) as z:
                assert z.testzip() is None
                for edit in edits:
                    xml = ET.fromstring(z.read("ppt/slides/slide"+edit['Page']+".xml"))
                    texts = [''.join(node.itertext()) for node in xml.findall('.//{*}txBody')]
                    assert any(edit['Edited'].replace('\r','').replace('\n','') in t for t in texts), (i,office,edit)
        totals = Counter()
        with pymupdf.open(Path('../小红书虚拟资料项目')/(name+'.pdf')) as pdf:
            assert len(pdf) == count
            for n, (page,slide) in enumerate(zip(pdf,deck.slides,strict=True),1):
                shapes = list(leaf_shapes(slide.shapes))
                texts = sum(s.has_text_frame and bool(s.text.strip()) for s in shapes)
                pics = [s for s in shapes if s.shape_type == Shape.PICTURE]
                bg = sum(s.width >= .95*deck.slide_width and s.height >= .95*deck.slide_height for s in pics)
                assert texts and bg == 1
                totals.update(text=texts,pictures=len(pics)-bg)
                pix = page.get_pixmap(matrix=pymupdf.Matrix(1280/page.rect.width,720/page.rect.height))
                src = Image.frombytes('RGB',(pix.width,pix.height),pix.samples).resize((1280,720))
                png,warnings = preview.render(n)
                approx = Image.open(BytesIO(png)).convert('RGB')
                views = [Image.open(ROOT/str(i)/app/f'{n}.png').convert('RGB') for app in ('ppt','wps')]
                for k, img in enumerate([src,*views]):
                    gallery.paste(img.resize((320,180)),(320*k,180*(n-1)))
                rows.append([name,n,texts,len(pics)-bg,*[compare(src,img)[0] for img in views],
                             *[compare(approx,img)[0] for img in views], ' '.join(warnings)])
        assert all(int(meta[k]) == v for k,v in totals.items())
        gallery.save(ROOT/f'contact-{i}.jpg',quality=92)
        print(name,totals,flush=True)
    with (ROOT/'pages.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['file','page','text','pictures','pdf_ppt','pdf_wps','preview_ppt','preview_wps','warnings'])
        writer.writerows(rows)
    print(len(rows),sum(bool(r[-1]) for r in rows),[round(sum(r[k] for r in rows)/len(rows),4) for k in range(4,8)])


if __name__ == '__main__':
    audit()
