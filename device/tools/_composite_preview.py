# -*- coding: utf-8 -*-
"""_composite_preview.py —— 概念验证：AI翻滚鲸鲨 + 现有缸内元素合成预览。临时脚本。"""
import sys, os
FW = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "firmware"))
sys.path.insert(0, FW)
sys.path.insert(0, os.path.join(FW, "themes", "bikini"))
from core.canvas import Canvas
from themes.bikini import theme
from PIL import Image

FR = r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_douyin_ref/gen/frames"
cv = Canvas(240, 240)
class Fake:
    cv = cv
    def get(self,k,d=None): return d
    def set(self,k,v): pass
TH = theme.Theme(Fake()); TH.setup({})

def ai_frame(k):
    im = Image.open(os.path.join(FR, "roll_%02d.png" % (k % 24))).convert("RGB")
    return im

shots = [0, 3, 6, 9, 12, 15, 18, 21]
out = Image.new("RGB", (8*240, 240), (4,4,8))
for j,k in enumerate(shots):
    TH.update(1/15)
    TH.draw(cv)
    # 基础缸画面
    base = Image.new("RGB",(240,240))
    px = base.load()
    for y in range(240):
        for x in range(240):
            v=(cv.buf[(y*240+x)*2]<<8)|cv.buf[(y*240+x)*2+1]
            px[x,y]=(((v>>11)&0x1F)<<3, ((v>>5)&0x3F)<<2, (v&0x1F)<<3)
    # 叠加 AI 鲸鲨（取亮像素，黑底透明）
    ai = ai_frame(k); ap = ai.load()
    for y in range(240):
        for x in range(240):
            r,g,b = ap[x,y]
            if r+g+b > 45:
                px[x,y]=(r,g,b)
    out.paste(base,(j*240,0))
out = out.resize((8*480,480), Image.NEAREST)
out.save("docs/ref/bikini/concept_ai_roll.png")
print("saved concept_ai_roll.png")
