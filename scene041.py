"""Conservative extraction of outlined warm objects resting on a sloping sill."""
import cv2
import numpy as np


def _sill(image, left, right, top, bottom):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    height = bottom - top
    width = right - left
    margin = round(.05 * width)
    if left < margin or right + margin >= gray.shape[1]:
        return None
    # Compare the dark rail at both ends and require a bright surface below.
    profiles = []
    for x in (left - margin // 2, right + margin // 2):
        strip = image[:, x - 5:x + 6]
        profiles.append(np.median(strip, axis=1).astype(np.uint8))
    rails = [top + int(np.argmin(np.mean(p[top:top + int(height*.55)], axis=1)))
             for p in profiles]
    if not .07 < (rails[0] - rails[1]) / (width + margin) < .24:
        return None
    for profile, rail in zip(profiles, rails):
        if (profile[rail].mean() > 130 or rail+height//2 >= len(profile)
                or profile[rail + height//4:rail + height//2].mean() < 195):
            return None
    return profiles, rails, margin


def extract_scene_object(image, blocked):
    """Return a repaired background, transparent object and box, or abstain."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    if w < 900:
        return None
    radius = max(1, round(w / 900))
    ink = cv2.inRange(gray, 0, 129)
    ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((2*radius+1,)*2, np.uint8))
    for contour in cv2.findContours(ink, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, width, height = cv2.boundingRect(contour)
        if not (.13*w < width < .30*w and 1.8 < width/height < 3
                and .55*h < y and y+height < .92*h
                and .57 < cv2.contourArea(contour)/(width*height) < .82):
            continue
        pad = round(.2 * height)
        l,t,r,b = x-pad,y-pad,x+width+pad,y+height+pad
        if l < 0 or t < 0 or r >= w or b >= h or blocked[t:b,l:r].any():
            continue
        core = np.zeros((b-t,r-l),np.uint8)
        cv2.drawContours(core,[contour],0,255,-1,offset=(-l,-t))
        pixels = image[t:b,l:r][core>0].astype(np.int16)
        blue, green, red = pixels.T
        if np.mean((red-green > 24) & (red > 192) & (green > blue)) < .5:
            continue
        sill = _sill(image,x,x+width,y,y+height)
        if sill is None:
            continue
        profiles, rails, margin = sill
        def dilate(m, n):
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*n+1,)*2)
            return cv2.dilate(m, kernel)

        core = cv2.morphologyEx(core,cv2.MORPH_CLOSE,np.ones((7,7),np.uint8))
        alpha = dilate(core,radius*2)
        rgba = cv2.cvtColor(image[t:b,l:r],cv2.COLOR_BGR2BGRA)
        rgba[:,:,3] = alpha
        clean = image.copy()
        yy,xx = np.indices((b-t,r-l))
        mix = ((xx+l-x+margin/2)/(width+margin)).clip(0,1)[:,:,None]
        slope = (rails[1]-rails[0])/(width+margin)
        z = yy+t-(xx+l-x+margin/2)*slope
        a = profiles[0][np.clip(np.rint(z).astype(int),0,h-1)]
        c = profiles[1][np.clip(np.rint(z+rails[1]-rails[0]).astype(int),0,h-1)]
        fill = a*(1-mix) + c*mix
        # The near side of the sill can carry the object's cast shadow.
        # Sample the lit surface beneath the rail and stop at unrelated ink.
        under = z > rails[0] + .36*height
        desk = np.median(profiles[0][rails[0]+height//4:rails[0]+height//2],axis=0)
        fill[under] = desk + .45*(a[under].astype(float)-desk).clip(-30,10)
        dist = cv2.distanceTransform(255-alpha,cv2.DIST_L2,5)
        original = image[t:b,l:r]
        blend = (1-dist/(radius*6)).clip(0,1)
        ink_below = (dist > .1) & (gray[t:b,l:r]<115)
        _, segments = cv2.connectedComponents((ink_below & under).astype(np.uint8))
        outside = np.unique(segments[-1])
        ink_below = np.isin(segments, outside[outside>0])
        ink_below = dilate(ink_below.astype(np.uint8), 1)
        unblocked = np.cumsum(ink_below & under, axis=0) == 0
        shadow = under & unblocked & (yy>pad+height*.5)
        blend[shadow] = (1 - (dist[shadow]-radius*9)/(radius*7)).clip(0,1)
        blend[under & ~unblocked] = 0.
        blend[alpha>0] = 1.
        # Recreate fine paper grain deterministically.
        fill += np.random.default_rng(0).normal(0,3,dist.shape)[:,:,None]
        weight = blend[:,:,None]
        clean[t:b,l:r] = np.clip(weight*fill + (1-weight)*original,0,255)
        l0,t0,w0,h0 = cv2.boundingRect(alpha)
        rgba = rgba[t0:t0+h0,l0:l0+w0]
        l,t,r,b = l+l0,t+t0,l+l0+w0,t+t0+h0
        return clean,rgba,(l,t,r,b)
    return None
