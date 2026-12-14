# -*- coding: utf-8 -*-
"""bones_bench.py —— MicroPython 骨骼形变渲染实测
用 c3 的真实照片鱼素材（24x13 等），实现 5 段骨骼形变，
测 16 条鱼/帧的耗时，验证 MicroPython 能否跑 25fps。

设计（MicroPython 友好）：
  - 不做旋转矩阵，用"逐列纵向偏移"近似骨骼弯曲（视觉等价，成本低一个量级）
  - 骨骼点沿鱼身 5 个位置，按正弦波相位错开 → 身体 S 形推进
  - 直接写 bytearray（buf[i]=hi; buf[i+1]=lo），不调 px() 函数
"""
import sys, time, json, math
sys.path.insert(0, "device/firmware/core")
from canvas import Canvas

FISH = json.load(open("device/assets/c3_fish.json"))
BONES = 5


def draw_fish_bones(cv, sp, cx, cy, phase, flip=False, scale=1.0):
    """骨骼形变绘制：逐源列，按骨骼插值算纵向偏移"""
    w, h = sp["w"], sp["h"]
    px = sp["px"]
    W = cv.w
    H = cv.h
    buf = cv.buf
    x0 = cx - w // 2
    y0 = cy - h // 2
    step = w / (BONES - 1.0)          # 骨骼间距
    # 5 个骨骼点：相位沿身长错开 → 从尾到头传播的波
    bx = [0.0] * BONES
    by = [0.0] * BONES
    for b in range(BONES):
        t = b / (BONES - 1.0)          # 0=头 1=尾
        bx[b] = b * step
        by[b] = math.sin(phase - t * 2.4) * (1.0 + t * 3.2)   # 尾摆幅大
    for sx in range(w):
        # 该源列落在哪个骨骼段
        bf = sx / step
        b = int(bf)
        if b >= BONES - 1:
            b = BONES - 2
        fr = bf - b
        dy = by[b] + (by[b + 1] - by[b]) * fr
        col = (w - 1 - sx) if flip else sx
        tx = x0 + sx
        if tx < 0 or tx >= W:
            continue
        ty = int(y0 + dy)
        for sy in range(h):
            y = ty + sy
            if y < 0 or y >= H:
                continue
            c = px[sy * w + col]
            a = c[3]
            if a < 100:
                continue
            # 粗略 alpha：暗背景上按比例压亮度（免真混合，MicroPython 快）
            r = c[0] * a >> 8
            g = c[1] * a >> 8
            b2 = c[2] * a >> 8
            # RGB565
            v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b2 >> 3)
            i = (y * W + tx) << 1
            buf[i] = v >> 8
            buf[i + 1] = v & 0xFF


def bench():
    cv = Canvas(240, 240)
    names = ["GUPPY01", "GUPPY02", "GUPPY03", "preview/プラティ"]
    n = 16
    frames = 30
    t0 = time.perf_counter()
    for f in range(frames):
        cv.clear()
        ph = f * 0.35
        for i in range(n):
            nm = names[i % len(names)]
            draw_fish_bones(cv, FISH[nm], 20 + (i * 13) % 200,
                            40 + (i * 17) % 160, ph + i * 0.7)
    dt = (time.perf_counter() - t0) / frames
    print("PC(CPython) 16条鱼骨骼形变: %.2f ms/帧 → %.0f fps" % (dt * 1000, 1 / dt))


if __name__ == "__main__":
    bench()
