"""Turns a photo into the dithered portrait bitmaps the card draws.

Run locally when the photo changes (needs opencv-python, numpy):
    python card/make_portrait.py path/to/photo.jpg
Writes card/portrait_light.txt and card/portrait_dark.txt: one row per line, '1' = pixel on.
The crop and the GrabCut hints below are tuned to dondurkheim.com/don.jpg (800x1000).
"""
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
COLS = 170

img = cv2.imread(sys.argv[1])
H, W = img.shape[:2]

# 1. Cut the person out of the background with GrabCut.
mask = np.full((H, W), cv2.GC_BGD, np.uint8)
mask[80:H, 70:W - 50] = cv2.GC_PR_BGD
cv2.ellipse(mask, (405, 230), (110, 140), 0, 0, 360, cv2.GC_PR_FGD, -1)
cv2.rectangle(mask, (110, 420), (720, H), cv2.GC_PR_FGD, -1)
cv2.ellipse(mask, (405, 260), (70, 100), 0, 0, 360, cv2.GC_FGD, -1)
cv2.rectangle(mask, (340, 380), (470, H), cv2.GC_FGD, -1)
cv2.rectangle(mask, (0, 0), (250, 400), cv2.GC_BGD, -1)
cv2.rectangle(mask, (560, 0), (W, 400), cv2.GC_BGD, -1)
bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
cv2.grabCut(img, mask, None, bgd, fgd, 10, cv2.GC_INIT_WITH_MASK)
fg = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
n, lab, stats, _ = cv2.connectedComponentsWithStats(fg)
fg = np.where(lab == 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA]), 255, 0).astype(np.uint8)
fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)))
fg = cv2.GaussianBlur(fg, (9, 9), 0)

# 2. Crop head and shoulders.
y0, y1, x0, x1 = 85, 780, 70, 740
g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)[y0:y1, x0:x1].astype(np.float32)
fg = fg[y0:y1, x0:x1]

# 3. Tone: stretch over the person only, unsharp mask for glasses/eyes/lapels.
lo, hi = np.percentile(g[fg > 128], [3, 97])
g = np.clip((g - lo) / (hi - lo), 0, 1)
g = np.clip(g + 0.9 * (g - cv2.GaussianBlur(g, (0, 0), 6)), 0, 1)
ink = np.clip((1.0 - g) * 1.08, 0, 1) ** 0.8

# 4. Coarse grid + 8x8 Bayer ordered dither.
rows = round(COLS * ink.shape[0] / ink.shape[1])
small = cv2.resize(ink, (COLS, rows), interpolation=cv2.INTER_AREA)
m = cv2.resize(fg, (COLS, rows), interpolation=cv2.INTER_AREA) > 140
b4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]])
b = (np.block([[4 * b4, 4 * b4 + 2], [4 * b4 + 3, 4 * b4 + 1]]) + 0.5) / 64
thr = np.tile(b, (rows // 8 + 1, COLS // 8 + 1))[:rows, :COLS]

# Light card: pixels are ink (shadows). Dark card: pixels are light, so dither the inverse.
for name, bits in [("light", (small > thr) & m), ("dark", ((1.0 - small) ** 1.4 > thr) & m)]:
    text = "\n".join("".join("1" if v else "0" for v in r) for r in bits)
    (HERE / f"portrait_{name}.txt").write_text(text + "\n", encoding="utf-8")
print(f"{COLS}x{rows}")
