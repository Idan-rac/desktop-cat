"""Turn a ChatGPT 'scruff' image (cat hanging from the scruff, white background) into a transparent sprite.

Usage: python tools/make_scruff.py <breed> path/to/image.png
Output: deskcat/assets/cats/<breed>_scruff.png (trimmed, the pinch point is at the top edge, max 700 px tall)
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

# keep the cat (largest blob + big nearby pieces such as a separated tail) and fill holes
m = (alpha > 60).astype(np.uint8)
n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
main = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
keep = [i for i in range(1, n) if i == main or st[i, cv2.CC_STAT_AREA] > 0.04 * st[main, cv2.CC_STAT_AREA]]
mask = np.isin(lab, keep).astype(np.uint8)
pad = cv2.copyMakeBorder(mask, 1, 1, 1, 1, cv2.BORDER_CONSTANT, 0)
cv2.floodFill(pad, None, (0, 0), 2)
solid = (pad[1:-1, 1:-1] != 2).astype(np.uint8)
inner = cv2.erode(solid, np.ones((3, 3), np.uint8), iterations=2)
alpha = np.where(solid == 1, np.maximum(alpha, inner * 255), 0).astype(np.uint8)

ys, xs = np.nonzero(alpha > 10)
rgba = np.dstack([np.array(img), alpha])[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
out = Image.fromarray(rgba)
if out.height > 700:
    out = out.resize((round(out.width * 700 / out.height), 700), Image.LANCZOS)
dst = os.path.join(os.path.dirname(__file__), "..", "deskcat", "assets", "cats", f"{breed}_scruff.png")
out.save(dst)
print("saved", dst, out.size)

