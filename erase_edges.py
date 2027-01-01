"""Recover clipped OCR line ends on light paper without erasing nearby artwork."""
import cv2
import numpy as np


def nested_repeat(line, lines):
    """Ignore repeated glyph fragments wholly inside a longer recognized title."""
    text = line["text"].strip()
    if len(text) < 3 or len(set(text)) != 1:
        return False
    x, y, r, b = line["bbox_pt"]
    for other in lines:
        if len(other["text"].strip()) <= len(text):
            continue
        l, t, u, v = other["bbox_pt"]
        if l <= x and t <= y and r <= u and b <= v:
            return True
    return False


def decoration(gray, rect, text):
    """Reject a lone Latin guess cropped from a much larger painted stroke."""
    x, y, r, b = rect
    h, w = b-y, r-x
    if not (len(text) == 1 and text.isascii() and text.isalnum()
            and h > .15 * gray.shape[0]):
        return False
    left, top = max(0, x-w), max(0, y-h)
    roi = gray[top:b+h, left:r+w]
    _, labels, stats, _ = cv2.connectedComponentsWithStats((roi < 165).astype(np.uint8))
    inside = labels[y-top:b-top, x-left:r-left]
    for i in np.unique(inside):
        if i:
            _, _, dw, dh, area = stats[i]
            count = np.count_nonzero(inside == i)
            if count > .04*w*h and area > count*1.5 and (dh > 1.35*h or dw > 1.5*w):
                return True
    return False


def suffix(text, marks, h, gray, r, y):
    """Require physical ink and matching punctuation geometry."""
    marks.sort()
    high = [(a,c,w,d) for a,c,w,d in marks if c < .26*h and .18*h < d < .52*h]
    if len(high) == 2 and (text.endswith(('！','？','。','!','?')) or '“' in text):
        a, b = high
        if (not text.endswith(('”','"')) and b[0] < 1.1*h and 0 < b[0]-a[0] < .4*h
                and abs(a[1]-b[1]) < .1*h and all(.3 < w/d < .85 for _,_,w,d in high)):
            return '”', b[0]+b[2]
    dots = [(a,w) for a,c,w,d in marks if .25*h < c < .62*h and .7 < w/d < 1.4]
    if len(dots) == 6 and not text.endswith(('…','.')):
        gaps = np.diff([a for a,_ in dots])
        if gaps.min() > .15*h and gaps.max() < .5*h:
            return '……', sum(dots[-1])
    for a,c,w,d in marks:
        if a > .4*h or c < .48*h or text.endswith(('。','，','：','！','？',',','.','!','?')):
            continue
        patch = gray[y+c:y+c+d,r+a:r+a+w]
        if (.7 < w/d < 1.3 and .18*h < d < .46*h and
                patch[d//2,w//2] > 170 and (patch < 155).mean() > .3):
            return '。', a+w
        if .35 < w/d < .75 and .25*h < d < .5*h and c+d > h:
            return '，', a+w
    return '', 0


def recover(gray, rect, text):
    x,y,r,b = rect
    h = b-y
    if not (24 <= h <= 112 and r-x > 3*h and
            sum('一' <= ch <= '鿿' for ch in text) >= 3):
        return rect, text
    # Dense strokes can cover more than half the box. Check the paper on
    # both sides of the line before treating a low median as dark artwork.
    line = gray[y:b, x:r]
    if np.median(line) < 175:
        band = round(h * .2)
        if y < band or b + band > gray.shape[0] or np.percentile(line, 85) < 190:
            return rect, text
        if any(np.percentile(strip, 10) < 190 for strip in
               (gray[y-band:y, x:r], gray[b:b+band, x:r])):
            return rect, text
    pad = round(h*.24)
    left, top = max(0,x-pad), max(0,y-pad)
    roi = gray[top:b+pad,left:r+round(2.3*h)]
    _, labels, stats, _ = cv2.connectedComponentsWithStats((roi < 156).astype(np.uint8))
    marks = []
    for u,v,w,d,area in stats[1:]:
        dx,dy = int(left+u-r),int(top+v-y)
        if (area >= .012*h*h and -.21*h < dx < 2*h and -.13*h < dy < .92*h
                and w < .45*h and .1*h < d < .55*h and dx+w > 0):
            marks.append((dx,dy,int(w),int(d)))
    symbol, end = suffix(text, marks, h, gray, r, y)
    right = r+end
    l,t,rr,bb = x,y,right,b
    for i in np.unique(labels[y-top:b-top,x-left:right-left]):
        if not i:
            continue
        u,v,w,d,area = map(int, stats[i])
        a,c = left+u,top+v
        if area < 5 or a < x-pad or c < y-pad or a+w > right+pad or c+d > b+pad:
            continue
        l,t,rr,bb = min(l,a),min(t,c),max(rr,a+w),max(bb,c+d)
    if (l,t,rr,bb) == rect and not symbol:
        return rect, text
    return (max(0,l-4),max(0,t-4),min(gray.shape[1],rr+4),min(gray.shape[0],bb+4)), text+symbol

def linked_labels(gray, lines, bounds):
    """Recover a regular row of four-character captions separated by links."""
    boxes = [bounds(line) for line in lines]
    out = {}
    for i, (x, y, r, b) in enumerate(boxes):
        h = b - y
        if not 24 <= h <= 75 or not 4*h <= r-x <= 6*h:
            continue
        cy = (y+b)/2
        row = sorted(( (l+u)/2, j) for j, (l,t,u,v) in enumerate(boxes)
                     if abs((t+v)/2-cy) < .35*h and .6*h <= v-t <= 1.4*h)
        if len(row) < 5 or row[0][1] != i:
            continue
        captions = [(cx,j) for cx,j in row if all('一' <= c <= '鿿' for c in lines[j]['text'])
                    and len(lines[j]['text']) in (4,5)]
        if len(captions) < 4 or captions[0] != row[0] or captions[-1] != row[-1]:
            continue
        centers = np.linspace(row[0][0], row[-1][0], len(captions))
        pitch = centers[1]-centers[0]
        if not 6*h < pitch < 10*h:
            continue
        half = round(.32*pitch)
        top, bottom = round(cy-.67*h), round(cy+.67*h)
        if top < 0 or bottom > len(gray) or centers[0]<half or centers[-1]+half>gray.shape[1]:
            continue
        # Require narrow, centered connector ink in every gap.
        def link(cx):
            a = round(cx)
            strip = gray[top:bottom,a-round(.56*h):a+round(.56*h)] < 135
            ys, xs = np.nonzero(strip)
            return (len(xs) > .04*h*h and np.ptp(xs) > .8*h and
                    np.max(abs(ys+top-cy)) < .48*h)
        if not all(link(c+pitch/2) for c in centers[:-1]):
            continue
        updates = {}
        for c, (cx,j) in zip(centers, captions):
            if abs(cx-c) > .24*pitch:
                break
            left = round(c)-half
            ink = gray[top:bottom,left:left+2*half] < 115
            starts = np.flatnonzero(np.diff(np.r_[False, ink.sum(axis=0)>1, False]))
            if len(starts)<8 or np.count_nonzero(starts[2::2]-starts[1:-1:2] >= .15*h) != 3:
                break
            if starts[0]<4 or starts[-1]>2*half-4:
                break
            text = lines[j]['text']
            if len(text)==5 and boxes[j][2] < c+.55*pitch:
                break
            updates[j] = ((left,top,left+2*half,bottom),text[:4])
        else:
            for cx,j in row:
                if j not in updates and lines[j]['text'].isascii() and len(lines[j]['text'])<=4 and any(
                        abs(cx-c-pitch/2)<.09*pitch for c in centers[:-1]):
                    updates[j] = None
            out.update(updates)
    return out

