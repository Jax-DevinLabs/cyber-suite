# -*- coding: utf-8 -*-
"""_clean_ai_frames.py —— AI帧单色相化+去噪，消除彩色伪影。临时脚本。"""
import os, cv2, numpy as np
from PIL import Image
BASE = r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_douyin_ref/gen"

# 每组目标色相 (RGB)
TARGET = {
    "whale": (90, 230, 255),   # 青
    "jelly": (200, 130, 255),  # 紫
    "puffer": (255, 220, 90),  # 黄
}

for key, (tr, tg, tb) in TARGET.items():
    src = os.path.join(BASE, "ai_" + key)
    dst = os.path.join(BASE, "clean_" + key)
    os.makedirs(dst, exist_ok=True)
    for k in range(24):
        im = np.array(Image.open(os.path.join(src, "%s_%02d.png" % (key, k))).convert("RGB"))
        # 亮度（取 max 通道，AI 素材亮线各通道不均）
        lum = im.max(2).astype(np.float32)
        # 色相过滤：只保留与目标色相接近的像素（AI素材的彩色伪影直接剔除）
        tgt = np.array([tr,tg,tb], np.float32)
        tgt = tgt / (np.linalg.norm(tgt)+1e-6)
        pxn = im.astype(np.float32) / (np.linalg.norm(im.astype(np.float32),axis=2,keepdims=True)+1e-6)
        sim = (pxn * tgt).sum(2)   # 余弦相似度
        keep = (lum > 45) & (sim > 0.55)
        m = keep.astype(np.uint8)*255
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2,2),np.uint8))
        lu = cv2.medianBlur(lum.astype(np.uint8),3).astype(np.float32)
        lu = lu * (m > 0)
        # 只保留轮廓线：Canny 边缘 + 膨胀1px，丢掉AI素材内部色斑/纹理
        edge = cv2.Canny(lu.astype(np.uint8), 40, 100)
        edge = cv2.dilate(edge, np.ones((2,2),np.uint8))
        lu = lu * (edge > 0)
        # 单色相化：亮度映射到目标色相 (暗部=目标色*0.35 光晕，亮部=目标色)
        out = np.zeros_like(im)
        for c, tv in enumerate((tr, tg, tb)):
            out[:,:,c] = np.clip(lu * (tv/255.0), 0, 255).astype(np.uint8)
        Image.fromarray(out).save(os.path.join(dst, "%s_%02d.png" % (key, k)))
    print(key, "cleaned 24 frames")
