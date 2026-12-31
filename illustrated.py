"""Render flattened illustrated slides using the PDF2PPT page model."""
from io import BytesIO
import unicodedata

import cv2
import numpy as np
import pymupdf
from pptx import Presentation
from pptx.util import Pt
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.dml.color import RGBColor


def picture(image):
    return BytesIO(cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 2])[1].tobytes())


def render(source, pages, output):
    deck = Presentation()
    with pymupdf.open(source) as doc:
        deck.slide_width = Pt(960)
        deck.slide_height = Pt(960 * doc[0].rect.height / doc[0].rect.width)
        for page, model in zip(doc, pages, strict=True):
            slide = deck.slides.add_slide(deck.slide_layouts[6])
            pix = page.get_pixmap(matrix=pymupdf.Matrix(1800/page.rect.width, 1800/page.rect.width))
            image = cv2.cvtColor(np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3), cv2.COLOR_RGB2BGR)
            h, w = image.shape[:2]
            mask = np.zeros((h, w), np.uint8)
            def bounds(item):
                a,b,c,d = item["bbox_pt"]
                return (max(0,int(a*w/page.rect.width)),max(0,int(b*h/page.rect.height)),
                        min(w,round(c*w/page.rect.width)),min(h,round(d*h/page.rect.height)))
            def position(x,y,r,b):
                return tuple(Pt(k*960/w) for k in (x,y,r-x,b-y))
            labels = []
            for line in model["elements"]:
                x,y,r,b = bounds(line)
                if r<=x or b<=y:
                    continue
                crop = image[y:b,x:r]
                gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
                dark = np.median(gray)>125
                color = np.median(crop[gray <= np.percentile(gray,6) if dark else gray >= np.percentile(gray,94)],axis=0)
                labels.append((line["text"],(x,y,r,b),RGBColor(*map(int,color[::-1]))))
                # On bright artwork preserve the landscape between dark strokes.
                if np.median(gray) > 185 and np.percentile(gray, 6) < 115:
                    ink = cv2.inRange(gray, 0, 154)
                    ink = cv2.dilate(ink, np.ones((9, 9), np.uint8))
                    cv2.bitwise_or(mask[y:b,x:r], ink, dst=mask[y:b,x:r])
                else:
                    cv2.rectangle(mask,(x-2,y-2),(r+2,b+2),255,-1)
            patches = []
            for region in model["image_regions"]:
                x,y,r,b = bounds(region)
                area = mask[y:b,x:r]
                if not area.size or area.any():
                    continue
                patches.append((picture(image[y:b,x:r]),position(x,y,r,b)))
                area[:] = 255
            # Fill only removed rectangles. Keep every other source pixel intact.
            if mask.any():
                small = cv2.resize(image,(600,h//3),interpolation=cv2.INTER_AREA)
                holes = cv2.resize(cv2.dilate(mask,np.ones((7,7),np.uint8)),(600,h//3))
                fill = cv2.inpaint(small,holes,3,cv2.INPAINT_NS)
                cv2.copyTo(cv2.resize(fill,(w,h)),mask,image)
            slide.shapes.add_picture(picture(image),0,0,deck.slide_width,deck.slide_height)
            for blob, box in patches:
                slide.shapes.add_picture(blob,*box)
            for value,(x,y,r,b),color in labels:
                frame = slide.shapes.add_textbox(*position(x,y,r,b)).text_frame
                frame.auto_size = MSO_AUTO_SIZE.NONE
                frame.word_wrap = False
                frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
                frame.vertical_anchor = MSO_ANCHOR.MIDDLE
                para = frame.paragraphs[0]
                para.alignment = PP_ALIGN.CENTER
                run = para.add_run()
                run.text = value
                units = sum(1 if unicodedata.east_asian_width(c) in "WF" else .57 for c in value)
                run.font.name = "Microsoft YaHei"
                run.font.size = Pt(max(1,min((b-y)*.78,(r-x)/units)*960/w))
                run.font.color.rgb = color
    deck.save(output)
