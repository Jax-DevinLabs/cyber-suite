# -*- coding: utf-8 -*-
"""_extract_ai_frames.py —— 三段AI素材统一抽帧到240x240 RGB565。临时脚本。"""
import av, os
from PIL import Image
BASE = r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_douyin_ref/gen"
JOBS = [
    ("whale_roll.mp4", "whale", 24, 0.62),
    ("jelly_drift.mp4", "jelly", 24, 0.55),
    ("puffer_spin.mp4", "puffer", 24, 0.45),
]
for src, key, N, scale in JOBS:
    c = av.open(os.path.join(BASE, src)); st = c.streams.video[0]
    total = st.frames or 120
    idxs = set(int(total*i/N) for i in range(N))
    out = os.path.join(BASE, "ai_" + key)
    os.makedirs(out, exist_ok=True)
    got = 0
    for i, fr in enumerate(c.decode(video=0)):
        if i in idxs:
            im = fr.to_image().convert("RGB")
            small = im.resize((int(240*scale), int(240*scale)), Image.LANCZOS)
            canvas = Image.new("RGB", (240, 240), (0, 0, 0))
            canvas.paste(small, ((240-small.width)//2, (240-small.height)//2))
            canvas.save(os.path.join(out, "%s_%02d.png" % (key, got)))
            got += 1
        if got >= N: break
    print(key, got, "frames")
