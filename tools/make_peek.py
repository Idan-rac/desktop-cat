"""Turn a ChatGPT 'peek' image (white background, straight cut at the bottom) into a transparent sprite.

Usage: python tools/make_peek.py <breed> path/to/image.png
Output: deskcat/assets/cats/<breed>_peek.png (trimmed, bottom row = the cut line, max 600 px wide)
"""
import os
import sys

import cv2
import numpy as np
from PIL import Image
from rembg import new_session, remove

breed, src = sys.argv[1], sys.argv[2]
img = Image.open(src).convert("RGB")
alpha = np.array(remove(img, session=new_session("isnet-general-use")))[:, :, 3]

# keep the cat (largest blob) and fill holes inside it
m = (alpha > 60).astype(np.uint8)
n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
main = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
mask = (lab == main).astype(np.uint8)
pad = cv2.copyMakeBorder(mask, 1, 1, 1, 1, cv2.BORDER_CONSTANT, 0)
cv2.floodFill(pad, None, (0, 0), 2)
solid = (pad[1:-1, 1:-1] != 2).astype(np.uint8)
inner = cv2.erode(solid, np.ones((3, 3), np.uint8), iterations=2)
alpha = np.where(solid == 1, np.maximum(alpha, inner * 255), 0).astype(np.uint8)

ys, xs = np.nonzero(alpha > 10)
rgba = np.dstack([np.array(img), alpha])[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
# make the bottom edge a clean straight cut: drop the last rows that are only partly opaque
rows_opaque = (rgba[:, :, 3] > 200).mean(axis=1)
bottom = len(rows_opaque) - 1
while bottom > 0 and rows_opaque[bottom] < 0.5 * rows_opaque.max():
    bottom -= 1
rgba = rgba[:bottom + 1]
out = Image.fromarray(rgba)
if out.width > 600:
    out = out.resize((600, round(out.height * 600 / out.width)), Image.LANCZOS)
dst = os.path.join(os.path.dirname(__file__), "..", "deskcat", "assets", "cats", f"{breed}_peek.png")
out.save(dst)
print("saved", dst, out.size)
