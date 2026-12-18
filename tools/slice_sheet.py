"""Cut a 7x7 cat sheet (rows = breeds, cols = poses) into aligned transparent sprites.

Usage: pip install rembg onnxruntime opencv-python pillow numpy
       python tools/slice_sheet.py path/to/sheet.png
Row bounds below match the current sheet; re-measure them for a new sheet.
"""
import numpy as np, cv2, os, sys
from PIL import Image
from rembg import remove, new_session
src = Image.open(sys.argv[1]).convert('RGB')
W, H = src.size
row_bounds = [(15,190),(206,375),(387,554),(567,734),(741,901),(909,1060),(1067,1207)]
breeds = ["orange","black","gray","ragdoll","tuxedo","siamese","calico"]
cols = ["sit","walk1","sleep","walk2","stretch","angry","happy"]
sess = new_session('isnet-general-use')
srcarr = np.array(src).astype(int)
dist = 255 - srcarr.min(axis=2)
def cat_boxes(y0, y1):
    m = (dist[y0:y1+1] > 45).astype(np.uint8)
    m = cv2.dilate(m, np.ones((9,9), np.uint8))
    n, lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
    comps = sorted([i for i in range(1,n)], key=lambda i: -st[i, cv2.CC_STAT_AREA])[:7]
    comps.sort(key=lambda i: st[i, cv2.CC_STAT_LEFT])
    return [(st[i,0], st[i,0]+st[i,2]) for i in comps]
crops = {}
for r,(y0,y1) in enumerate(row_bounds):
    boxes = cat_boxes(y0, y1)
    assert len(boxes) == 7, boxes
    print(breeds[r], [b for b in boxes])
    for c in range(7):
        x0, x1 = max(0, boxes[c][0]-10), min(W, boxes[c][1]+10)
        cell = src.crop((x0, y0, x1, y1+1))
        a = np.array(remove(cell, session=sess))[:,:,3]
        m = (a > 60).astype(np.uint8)
        n, lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
        # main cat = biggest component whose centroid is in the middle 70% of the cell
        cand = list(range(1,n))
        main = max(cand, key=lambda i: st[i, cv2.CC_STAT_AREA])
        big = st[main, cv2.CC_STAT_AREA]
        bx,by,bw,bh = st[main,:4]
        keep = [i for i in range(1,n) if i==main or (st[i,cv2.CC_STAT_AREA] > 0.04*big and
                 bx-5 <= cen[i][0] <= bx+bw+5 and by-5 <= cen[i][1] <= by+bh+5)]
        mask = np.isin(lab, keep).astype(np.uint8)
        # fill holes inside the cat
        ff = mask.copy(); pad = cv2.copyMakeBorder(ff,1,1,1,1,cv2.BORDER_CONSTANT,0)
        cv2.floodFill(pad, None, (0,0), 2)
        solid = (pad[1:-1,1:-1] != 2).astype(np.uint8)
        inner = cv2.erode(solid, np.ones((3,3),np.uint8), iterations=2)
        alpha = np.where(solid==1, np.maximum(a, inner*255), 0).astype(np.uint8)
        rgb = np.array(cell)
        ys, xs = np.nonzero(alpha > 10)
        rgba = np.dstack([rgb, alpha])[ys.min():ys.max()+1, xs.min():xs.max()+1]
        crops[(breeds[r], cols[c])] = rgba
maxw = max(v.shape[1] for v in crops.values()); maxh = max(v.shape[0] for v in crops.values())
CW, CH, FEET = 192, 180, 174
scale = min((CW-4)/maxw, (FEET-6)/maxh)
print('max', maxw, maxh, 'scale', round(scale,3))
out = os.path.join(os.path.dirname(__file__), '..', 'deskcat', 'assets', 'cats'); os.makedirs(out, exist_ok=True)
sheet = Image.new('RGBA', (CW*7, CH*7), (120,140,170,255))
for (b,p), rgba in crops.items():
    h, w = rgba.shape[:2]
    nw, nh = max(1,round(w*scale)), max(1,round(h*scale))
    img = Image.fromarray(rgba).resize((nw, nh), Image.LANCZOS)
    canvas = Image.new('RGBA', (CW, CH), (0,0,0,0))
    canvas.paste(img, ((CW-nw)//2, FEET-nh), img)
    canvas.save(f'{out}/{b}_{p}.png')
    sheet.paste(canvas, (cols.index(p)*CW, breeds.index(b)*CH), canvas)
sheet.convert('RGB').save(os.path.join(out, '..', 'sheet_check.png'))
# tray icons: square crop around the head of the sitting cat
for b in breeds:
    im = np.array(Image.open(f'{out}/{b}_sit.png'))
    ys, xs = np.nonzero(im[:,:,3] > 20)
    side = xs.max() - xs.min()
    cx = (xs.min() + xs.max()) // 2
    top = ys.min()
    Image.fromarray(im).crop((cx - side//2, top, cx + side//2, top + side)).resize((64, 64), Image.LANCZOS).save(f'{out}/{b}_icon.png')
