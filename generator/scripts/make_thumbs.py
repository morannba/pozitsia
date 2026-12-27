"""Small home-page thumbnails (480x270 WebP) for every photo in images.json and new_images.json.

Usage (from the repo root): python3 generator/scripts/make_thumbs.py
Writes img/thumb/<file>. Only missing thumbnails are made. Needs Pillow, so run it
locally after adding photos and commit img/thumb/ (the daily workflow has no Pillow).
"""
import json, os
from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
os.makedirs(os.path.join(ROOT, "img", "thumb"), exist_ok=True)
made = 0
for js in ("images.json", "new_images.json"):
    p = os.path.join(ROOT, "generator", js)
    if not os.path.exists(p): continue
    for im in json.load(open(p, encoding="utf-8")).values():
        src, dst = os.path.join(ROOT, "img", im["file"]), os.path.join(ROOT, "img", "thumb", im["file"])
        if os.path.exists(dst) or not os.path.exists(src): continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with Image.open(src) as I:
            I = I.convert("RGB")
            w, h = I.size; t = 16 / 9
            if w / h > t: c = int(h * t); I = I.crop(((w - c) // 2, 0, (w - c) // 2 + c, h))
            elif w / h < t: c = int(w / t); I = I.crop((0, (h - c) // 2, w, (h - c) // 2 + c))
            I.resize((480, 270), Image.LANCZOS).save(dst, "WEBP", quality=62, method=6)
        made += 1
print(f"{made} thumbnails made")
