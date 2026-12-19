# -*- coding: utf-8 -*-
"""_make_roll_frames.py —— 把 AI 生成的鲸鲨翻滚视频抽帧→240x240 RGB565 →精灵帧。临时脚本。"""
import av, os
from PIL import Image

SRC = r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_douyin_ref/gen/whale_roll.mp4"
OUT = r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_douyin_ref/gen/frames"
os.makedirs(OUT, exist_ok=True)

c = av.open(SRC); st = c.streams.video[0]
N = 24   # 5秒取24帧，循环播放
total = st.frames or 120
idxs = [int(total * i / N) for i in range(N)]
want = set(idxs)
got = 0
for i, fr in enumerate(c.decode(video=0)):
    if i in want:
        im = fr.to_image().convert("RGB").resize((240, 240), Image.LANCZOS)
        im.save(os.path.join(OUT, "roll_%02d.png" % got))
        got += 1
    if got >= N: break
print("saved", got, "frames")

# 拼一张确认图
out = Image.new("RGB", (6*160, 4*160), (4,4,8))
for k in range(got):
    im = Image.open(os.path.join(OUT, "roll_%02d.png" % k)).resize((160,160))
    out.paste(im, ((k%6)*160, (k//6)*160))
out.save(os.path.join(OUT, "_montage.png"))
print("montage saved")
