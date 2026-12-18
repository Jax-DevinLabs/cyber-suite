# -*- coding: utf-8 -*-
"""_bake_ai_seq.py —— AI序列帧裁bbox烘焙，追加到现有bikini精灵bin。临时脚本。"""
import os
from PIL import Image
BASE = r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_douyin_ref/gen"
OUT = "firmware/themes/bikini"
W = H = 240

def rgb565(r,g,b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)

# 加载现有 bin + index
import sys
sys.path.insert(0, OUT)
import importlib.util
spec = importlib.util.spec_from_file_location("oldidx", os.path.join(OUT, "bikini_index.py"))
old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
SPR = dict(old.SPRITES)
blob = bytearray(open(os.path.join(OUT, "bikini_sprites.bin"), "rb").read())

for key in ("whale", "jelly", "puffer"):
    folder = os.path.join(BASE, "clean_" + key)
    for k in range(24):
        im = Image.open(os.path.join(folder, "%s_%02d.png" % (key, k))).convert("RGB")
        px = im.load()
        # 找亮像素bbox（阈值 sum>45）
        xs=[]; ys=[]
        for y in range(H):
            for x in range(W):
                if sum(px[x,y])>45: xs.append(x); ys.append(y)
        if not xs:
            xs=[0]; ys=[0]
        x0,x1,y0,y1 = min(xs),max(xs),min(ys),max(ys)
        w,h = x1-x0+1, y1-y0+1
        off = len(blob)
        for y in range(y0,y1+1):
            for x in range(x0,x1+1):
                r,g,b = px[x,y]
                v = rgb565(r,g,b) if sum(px[x,y])>45 else 0
                blob.append(v>>8); blob.append(v&0xFF)
        SPR["ai_%s_%d" % (key,k)] = (w,h,off,x0,y0)
    print(key, "24 frames appended")

# 写回 bin + index
with open(os.path.join(OUT, "bikini_sprites.bin"), "wb") as f: f.write(blob)
lines = ["# -*- coding: utf-8 -*-", "# 自动生成：精灵索引 name -> (w,h,offset,ax,ay)", "SPRITES = {"]
for k,v in sorted(SPR.items()): lines.append("    %r: %r," % (k,v))
lines.append("}")
lines.append("SPR_SIZE = %d" % len(blob))
open(os.path.join(OUT, "bikini_index.py"), "w").write("\n".join(lines)+"\n")
print("bin:", len(blob), "bytes, keys:", len(SPR))
