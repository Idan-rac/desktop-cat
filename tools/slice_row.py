"""Cut ONE breed's 7-pose row (from ChatGPT) into aligned transparent sprites, replacing that breed's sprites.

Order in the row, left to right: sit, walk1, sleep, walk2, stretch, angry, happy
Usage: pip install rembg onnxruntime opencv-python pillow numpy
       python tools/slice_row.py orange path/to/row.png

The sitting cat is scaled to the same height as before, so all breeds stay the same size on screen.
"""
import os
import sys

import cv2
import numpy as np
from PIL import Image
from rembg import new_session, remove

POSES = ["sit", "walk1", "sleep", "walk2", "stretch", "angry", "happy"]
CW, CH, FEET = 192, 180, 174          # sprite canvas, paws on row 174
REF_SIT_HEIGHT = 146                  # height of a sitting cat in the canvas (old orange; other breeds 116-146)

breed, src = sys.argv[1], sys.argv[2]
out_dir = os.path.join(os.path.dirname(__file__), "..", "deskcat", "assets", "cats")
img = Image.open(src).convert("RGB")
arr = np.array(img).astype(int)

# 1) find the 7 cats: non-white pixels, merged a little, 7 biggest blobs sorted left -> right
raw = ((255 - arr.min(axis=2)) > 40).astype(np.uint8)
# merge each cat's pieces (whiskers, tail tip); if two cats touch, retry with less merging
for k in (15, 9, 5, 3, 1):
    fg = cv2.dilate(raw, np.ones((k, k), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(fg, 8)
    big = [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] > 0.02 * fg.size / 7]
    if len(big) >= 7:
        break
blobs = sorted(big, key=lambda i: -st[i, cv2.CC_STAT_AREA])[:7]
blobs.sort(key=lambda i: st[i, cv2.CC_STAT_LEFT])
if len(blobs) != 7:
    sys.exit(f"expected 7 cats, found {len(blobs)}")
print("merge kernel", k)

session = new_session("isnet-general-use")
crops = []
for i in blobs:
    x, y, w, h = st[i, :4]
    box = (max(0, x - 12), max(0, y - 12), min(img.width, x + w + 12), min(img.height, y + h + 12))
    cell = img.crop(box)
    a = np.array(remove(cell, session=session))[:, :, 3]
    m = (a > 60).astype(np.uint8)
    k, lab2, st2, _ = cv2.connectedComponentsWithStats(m, 8)
    main = 1 + int(np.argmax(st2[1:, cv2.CC_STAT_AREA]))
    keep = [j for j in range(1, k) if j == main or st2[j, cv2.CC_STAT_AREA] > 0.04 * st2[main, cv2.CC_STAT_AREA]]
    mask = np.isin(lab2, keep).astype(np.uint8)
    pad = cv2.copyMakeBorder(mask, 1, 1, 1, 1, cv2.BORDER_CONSTANT, 0)
    cv2.floodFill(pad, None, (0, 0), 2)
    solid = (pad[1:-1, 1:-1] != 2).astype(np.uint8)
    inner = cv2.erode(solid, np.ones((3, 3), np.uint8), iterations=2)
    alpha = np.where(solid == 1, np.maximum(a, inner * 255), 0).astype(np.uint8)
    ys, xs = np.nonzero(alpha > 10)
    crops.append(np.dstack([np.array(cell), alpha])[ys.min():ys.max() + 1, xs.min():xs.max() + 1])

# 2) one scale for all 7 poses: sitting cat -> REF_SIT_HEIGHT, but never wider/taller than the canvas
scale = REF_SIT_HEIGHT / crops[0].shape[0]
scale = min(scale, (CW - 4) / max(c.shape[1] for c in crops), (FEET - 4) / max(c.shape[0] for c in crops))
print(f"scale {scale:.3f}")

# 3) paste every pose bottom-centred on the canvas
for pose, rgba in zip(POSES, crops):
    h, w = rgba.shape[:2]
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    sprite = Image.fromarray(rgba).resize((nw, nh), Image.LANCZOS)
    canvas = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    canvas.paste(sprite, ((CW - nw) // 2, FEET - nh), sprite)
    canvas.save(os.path.join(out_dir, f"{breed}_{pose}.png"))
    print(f"{pose:8s} {nw}x{nh}")

# 4) tray icon: square crop around the head of the sitting cat
sit = np.array(Image.open(os.path.join(out_dir, f"{breed}_sit.png")))
ys, xs = np.nonzero(sit[:, :, 3] > 20)
side = xs.max() - xs.min()
cx, top = (xs.min() + xs.max()) // 2, ys.min()
Image.fromarray(sit).crop((cx - side // 2, top, cx + side // 2, top + side)).resize((64, 64), Image.LANCZOS) \
    .save(os.path.join(out_dir, f"{breed}_icon.png"))
print("done")
