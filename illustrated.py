"""Render flattened illustrated slides using the PDF2PPT page model."""
from io import BytesIO
import unicodedata
import sys
from pathlib import Path
from vertical_ink import column
from label_color import sample_label
from segmentation import regions_for, supplemental_regions
from repair032 import repair_object_background, cut_paper_object
from scene041 import extract_scene_object
from erase_edges import decoration, nested_repeat, recover, linked_labels
from cards033 import find_repeated_cards, restore_paper
from extras033 import find_label_panels
from mosaic033 import repair_text_strokes, try_text_mask, clean_halos

runtime = Path(__file__).resolve().parent / "vendor/rebuild/skills/image-to-editable-ppt/cli/editppt/runtime"
sys.path.insert(0, str(runtime))
from page_text_metrics import measure_crop


import cv2
import numpy as np
import pymupdf
from pptx import Presentation
from pptx.util import Pt
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.dml.color import RGBColor


def detail_source(page, analysis):
    """Keep segmentation coordinates stable and render the output at source density."""
    width = analysis.shape[1]
    for item in page.get_image_info():
        rect = pymupdf.Rect(item["bbox"])
        if rect.width >= page.rect.width * .75 and rect.height >= page.rect.height * .75:
            width = max(width, round(item["width"] * page.rect.width / rect.width))
    # Bound per-page allocation for untrusted PDFs on the small pilot host.
    width = min(width, 4096, int((12_000_000 * page.rect.width / page.rect.height)**.5))
    if width <= analysis.shape[1]:
        return analysis
    scale = width / page.rect.width
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale))
    return cv2.cvtColor(np.frombuffer(pix.samples_mv, np.uint8).reshape(
        pix.height, pix.width, 3), cv2.COLOR_RGB2BGR)


def detail_layer(source, analysis, layer, x=0, y=0):
    """Use source pixels wherever the layer has not been retouched."""
    h, w = layer.shape[:2]
    if source is analysis:
        return layer
    sy, sx = source.shape[0] / analysis.shape[0], source.shape[1] / analysis.shape[1]
    crop = source[round(y*sy):round((y+h)*sy), round(x*sx):round((x+w)*sx)]
    size = (crop.shape[1], crop.shape[0])
    colors = layer[:, :, :3]
    changed = np.any(colors != analysis[y:y+h, x:x+w], axis=2).astype(np.uint8)
    if changed.any():
        # Cover antialiased edges of erased strokes without blurring the original.
        mask = cv2.resize(changed * 255, size, interpolation=cv2.INTER_NEAREST_EXACT)
        crop = cv2.copyTo(cv2.resize(colors, size, interpolation=cv2.INTER_CUBIC), mask, crop.copy())
    if layer.shape[2] == 4:
        return np.dstack((crop, cv2.resize(layer[:, :, 3], size)))
    return crop


def picture(image):
    return BytesIO(cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 2])[1].tobytes())


def sloped_title(gray):
    """Measure a single dark title without fitting the scenery in its OCR box."""
    height, width = gray.shape
    if height < 100 or width < 2 * height or np.median(gray) < 180:
        return None
    dark_level = float(np.percentile(gray, 6))
    if dark_level > 113:
        return None
    seed = cv2.inRange(gray, 0, min(134, round(dark_level + 18)))
    rows, cols = np.nonzero(seed)
    if len(rows) < max(300, .045 * gray.size):
        return None
    slope, intercept = np.polyfit(cols, rows, 1)
    angle = float(np.degrees(np.arctan(slope)))
    distance = rows - (slope * cols + intercept)
    if not 5 <= abs(angle) <= 22 or np.std(distance) > .16 * height:
        return None
    # All horizontal sections must support the line, so isolated art is rejected.
    sections = np.linspace(0, width, 7)
    for left, right in zip(sections[:-1], sections[1:]):
        section = (cols >= left) & (cols < right)
        if section.sum() < .025 * len(rows) or abs(np.median(distance[section])) > .19 * height:
            return None
    cosine = 1 / np.hypot(1, slope)
    sine = slope * cosine
    u = cosine * cols + sine * rows
    v = cosine * rows - sine * cols
    u0, u1 = np.percentile(u, [1, 99])
    v0, v1 = np.percentile(v, [1, 99])
    if u1 - u0 < .73 * width:
        return None
    uc, vc = (u0 + u1) / 2, (v0 + v1) / 2
    cx, cy = cosine * uc - sine * vc, sine * uc + cosine * vc
    half_width, half_height = min(width / 2, (u1-u0) * .54), (v1-v0) * .66
    box = (cx-half_width, cy-half_height, cx+half_width, cy+half_height)
    radius = min(21, max(8, round(.12 * (v1-v0))))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*radius+1,)*2)
    return angle, box, cv2.dilate(seed, kernel)


def render(source, pages, output, editing=False):
    deck = Presentation()
    with pymupdf.open(source) as doc:
        deck.slide_width = Pt(960)
        deck.slide_height = Pt(960 * doc[0].rect.height / doc[0].rect.width)
        from cloud_progress import report
        for index, (page, model) in enumerate(zip(doc, pages, strict=True), 1):
            report("render", index, len(doc))
            slide = deck.slides.add_slide(deck.slide_layouts[6])
            pix = page.get_pixmap(matrix=pymupdf.Matrix(1800/page.rect.width, 1800/page.rect.width))
            image = cv2.cvtColor(np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3), cv2.COLOR_RGB2BGR)
            h, w = image.shape[:2]
            source_pixels = detail_source(page, image)
            mask = np.zeros((h, w), np.uint8)
            precision_strokes = np.zeros_like(mask)
            def bounds(item):
                a,b,c,d = item["bbox_pt"]
                return (max(0,int(a*w/page.rect.width)),max(0,int(b*h/page.rect.height)),
                        min(w,round(c*w/page.rect.width)),min(h,round(d*h/page.rect.height)))
            def position(x,y,r,b):
                return tuple(Pt(k*960/w) for k in (x,y,r-x,b-y))
            blocked = mask.copy()
            labels = []
            columns = {}
            fills = []
            page_gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            linked = linked_labels(page_gray, model["elements"], bounds)
            for index, line in enumerate(model["elements"]):
                if index in linked:
                    if linked[index] is None:
                        continue
                    box, value = linked[index]
                    x,y,r,b = box
                    blocked[y:b,x:r] = 255
                    ink = cv2.inRange(page_gray[y:b,x:r], 0, 154)
                    color = np.median(image[y:b,x:r][ink > 0], axis=0)
                    mask[y:b,x:r] |= cv2.dilate(ink, np.ones((7,7),np.uint8))
                    labels.append((value,box,RGBColor(*map(int,color[::-1])),0))
                    continue
                if nested_repeat(line, model["elements"]):
                    continue
                x,y,r,b = bounds(line)
                if r<=x or b<=y:
                    continue
                if decoration(page_gray, (x,y,r,b), line["text"].strip()):
                    continue
                (x,y,r,b), value = recover(page_gray, (x,y,r,b), line["text"])
                crop = image[y:b,x:r]
                vertical = column(crop, value)
                if vertical is not None:
                    ink, color = vertical
                    box = (x,y,r,b)
                    l,t = max(0,x-6),max(0,y-6)
                    u,v = min(w,r+6),min(h,b+6)
                    padded = np.zeros((v-t,u-l), np.uint8)
                    padded[y-t:b-t,x-l:r-l] = ink
                    padded = cv2.dilate(padded, cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(5,5)))
                    columns[box] = ((l,t,u,v), padded)
                    blocked[y:b,x:r] = 255
                    mask[t:v,l:u] |= padded
                    labels.append((value,box,RGBColor(*map(int,color[::-1])),0))
                    continue
                gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
                # Large pale round ornaments are frequently misread as a lone O.
                if line["text"].strip() in ("O", "o") and b-y > .16*h and gray.min() > 170:
                    continue
                dark = np.median(gray)>125
                color = np.median(crop[gray <= np.percentile(gray,6) if dark else gray >= np.percentile(gray,94)],axis=0)
                blocked[y:b,x:r] = 255
                measured = measure_crop(gray, clean_border=False)
                angle = 0
                box = (x,y,r,b)
                if measured["ok"] and measured["line_count"] == 1 and b-y > 125:
                    dx,dy,dw,dh = measured["bbox"]
                    if dw > .85*(r-x) and dh > .65*(b-y):
                        box = (x+dx,y+dy,x+dx+dw,y+dy+dh)
                sloped = sloped_title(gray) if len(line["text"].strip()) >= 4 else None
                sampled = None if sloped else sample_label(image, (x, y, r, b))
                if sampled:
                    color, patch = sampled
                    if patch is not None:
                        l, t, ink, filled = patch
                        dy, dx = ink.shape
                        mask[t:t+dy, l:l+dx] |= ink
                        fills.append(patch)
                        labels.append((value, box, RGBColor(*map(int, color[::-1])), angle))
                        continue
                if sloped:
                    angle, (l,t,hx,hy), ink = sloped
                    box = (x+l,y+t,x+hx,y+hy)
                    cv2.bitwise_or(mask[y:b,x:r],ink,dst=mask[y:b,x:r])
                elif b-y > 145 and dark and r-x > (b-y)*2 and np.percentile(gray, 6) < 115:
                    ink = cv2.inRange(gray,0,154)
                    rows, cols = np.nonzero(ink)
                    if measured["ok"] and len(rows)>300:
                        slope, intercept = np.polyfit(cols,rows,1)
                        residual = rows-(slope*cols+intercept)
                        if .075 < abs(slope) < .42 and np.std(residual)<.22*(b-y):
                            angle = float(np.degrees(np.arctan(slope)))
                    k = min(33,2*round(.065*(b-y))+1)
                    ink = cv2.dilate(ink,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(k,k)))
                    cv2.bitwise_or(mask[y:b,x:r],ink,dst=mask[y:b,x:r])
                elif np.median(gray) > 185 and np.percentile(gray,6)<115:
                    ink = cv2.dilate(cv2.inRange(gray,0,154),np.ones((9,9),np.uint8))
                    cv2.bitwise_or(mask[y:b,x:r],ink,dst=mask[y:b,x:r])
                else:
                    ink = try_text_mask(gray, line["text"])
                    if ink is None:
                        cv2.rectangle(mask,(x-2,y-2),(r+2,b+2),255,-1)
                    else:
                        cv2.bitwise_or(mask[y:b,x:r], ink, dst=mask[y:b,x:r])
                        cv2.bitwise_or(precision_strokes[y:b,x:r], ink,
                                       dst=precision_strokes[y:b,x:r])
                labels.append((value,box,RGBColor(*map(int,color[::-1])),angle))
            text_mask = mask.copy()
            patches = []
            cards = []
            corners = []
            bridges = []
            transparent_objects = np.zeros_like(mask)
            existing = [bounds(region) for region in model["image_regions"]]
            compact = page.rect.width < 1000
            for x,y,r,b in regions_for(image, blocked, existing):
                if compact and min(x, y, w-r, h-b) < 5:
                    continue
                area = mask[y:b,x:r]
                if not area.size or area.any():
                    continue
                cut = cut_paper_object(image, (x, y, r, b), mask, blocked)
                pixels = image[y:b, x:r]
                if cut is not None:
                    pixels, repaired, (x, y, r, b) = cut
                    area = mask[y:b, x:r]
                    bridges.append((x, y, r, b, repaired))
                patches.append((picture(detail_layer(source_pixels, image, pixels, x, y)), position(x, y, r, b)))
                area[:] = 255
                if (x == 0 or r == w) and (y == 0 or b == h) and r-x < w*.35 and b-y < h*.45:
                    corners.append((x,y,r,b))
            if not patches:
                if compact:
                    from paper042 import paper_subjects
                    regions = paper_subjects(image, blocked)
                else:
                    regions = supplemental_regions(image, blocked)
                for (x, y, r, b), alpha in regions:
                    area = mask[y:b, x:r]
                    foreground = alpha > 0
                    if not foreground.any() or area[foreground].any():
                        continue
                    rgba = cv2.cvtColor(image[y:b, x:r], cv2.COLOR_BGR2BGRA)
                    rgba[:, :, 3] = alpha
                    patches.append((picture(detail_layer(source_pixels, image, rgba, x, y)), position(x, y, r, b)))
                    area[foreground] = 255
                    transparent_objects[y:b, x:r][foreground] = 255
            # Fill only removed rectangles. Keep every other source pixel intact.
            if mask.any():
                holes = cv2.dilate(mask, np.ones((7, 7), np.uint8))
                fill = cv2.inpaint(image, holes, 3, cv2.INPAINT_NS)
                background = cv2.copyTo(fill, mask, image.copy())
                for rect in corners:
                    restore_paper(image, background, rect, mask)
                repair_text_strokes(image, background, precision_strokes)
                if transparent_objects.any():
                    repair_object_background(image, background, transparent_objects, blocked)
            else:
                background = image
            for l, t, ink, filled in fills:
                dy, dx = ink.shape
                cv2.copyTo(filled, ink, background[t:t+dy, l:l+dx])
            if not patches:
                cards = find_repeated_cards(image, blocked) or find_label_panels(image, blocked)
                if cards:
                    cleared = background.copy()
                    card_mask = np.zeros_like(mask)
                    for (x, y, r, b), alpha in cards:
                        card = cv2.cvtColor(background[y:b, x:r], cv2.COLOR_BGR2BGRA)
                        card[:, :, 3] = alpha
                        patches.append((picture(detail_layer(source_pixels, image, card, x, y)), position(x, y, r, b)))
                        card_mask[y:b, x:r] |= alpha
                    repair_object_background(background, cleared, card_mask, blocked & ~card_mask)
                    for rect, alpha in cards:
                        restore_paper(background, cleared, rect, card_mask | blocked, alpha)
                    background = cleared
            for x, y, r, b, repaired in bridges:
                background[y:b, x:r] = repaired
            for (x,y,r,b), ink in columns.values():
                # Sample nearby paper texture at full resolution, including box edges.
                l, t = max(0, x-8), max(0, y-8)
                source_crop = image[t:b+8,l:r+8]
                holes = mask[t:b+8,l:r+8]
                fixed = cv2.inpaint(source_crop, holes, 3, cv2.INPAINT_NS)
                from vertical_ink import restore_grain
                restored = restore_grain(source_crop, fixed, holes)
                cv2.copyTo(restored[y-t:b-t,x-l:r-l], ink, background[y:b,x:r])
            if not patches:
                scene = extract_scene_object(background, blocked)
                if scene is not None:
                    background, rgba, (x, y, r, b) = scene
                    patches.append((picture(detail_layer(source_pixels, image, rgba, x, y)), position(x, y, r, b)))
            output_bg = detail_layer(source_pixels, image, background)
            horizontal = [box for _, box, _, angle in labels if not angle and box not in columns]
            clean_halos(output_bg, text_mask, horizontal)
            slide.shapes.add_picture(picture(output_bg), 0, 0, deck.slide_width, deck.slide_height)
            pictures = [slide.shapes.add_picture(blob,*box) for blob,box in patches]
            members = [[] for _ in cards]
            for value,(x,y,r,b),color,angle in labels:
                shape = slide.shapes.add_textbox(*position(x,y,r,b))
                for i, ((left, top, right, bottom), alpha) in enumerate(cards):
                    cx, cy = int((x+r)/2), int((y+b)/2)
                    if left <= cx < right and top <= cy < bottom and alpha[cy-top,cx-left]:
                        members[i].append(shape)
                        break
                shape.rotation = angle
                frame = shape.text_frame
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
                if (x,y,r,b) in columns:
                    frame._txBody.bodyPr.set("vert", "eaVert")
                    shape.top += Pt(2)
                    pitch = (b-y)/len(value)*960/w
                    size = min(.78*pitch, .86*(r-x)*960/w)
                    run.font.size = Pt(size)
                    run.font.bold = True
                    from pptx.oxml.xmlchemy import OxmlElement
                    ea = OxmlElement("a:ea")
                    ea.set("typeface", "Microsoft YaHei")
                    run._r.get_or_add_rPr().append(ea)
                    run._r.get_or_add_rPr().set("spc", str(round((pitch-size)*100)))
            for i, items in enumerate(members):
                if items:
                    slide.shapes.add_group_shape([pictures[i], *items])
    if editing:
        from edit_room import reserve
        for slide in deck.slides:
            reserve(slide, deck.slide_width, deck.slide_height)
    deck._element.set("autoCompressPictures", "0")
    deck.save(output)
