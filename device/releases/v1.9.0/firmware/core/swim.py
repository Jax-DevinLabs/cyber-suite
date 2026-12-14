# -*- coding: utf-8 -*-
# core/swim.py —— 精灵的"游动变形"渲染器（软件版）
#
# 复刻 6xdax/holocubic-realistic-aquarium realistic_scene.cpp:234-310
#
# 核心：把鱼精灵按 x 切成三段（头/臀/尾），各段有独立相位：
#   hips_beat = sin(phase - 65°)   臀
#   tail_beat = sin(phase - 135°)  尾（比臀晚 70°）
# 然后逐列做垂直偏移 + 掉头时尾巴滞后。
#
# 这样静态精灵就变成"身体波动、尾巴甩"的活鱼。
import math


SWIM_SCALE = 0.30       # 摆幅系数（按鱼高比例）
PHASE_HIPS = 65.0      # 臀相位滞后（度）
PHASE_TAIL = 135.0     # 尾相位滞后（度）—— 比臀晚 70°


def draw_swimming(cv, sprite, cx, cy, phase, effort, flip=False,
                  scale=1.0, side_lag=0.0, glow=0, trail=None, cos_h=1.0, sin_h=0.0):
    """画一条会摆尾的鱼。
    sprite: {w,h,px,a}；phase: 弧度；effort: 0..1 摆尾力度（冲刺时大）
    side_lag: -1..1 掉头滞后（尾巴还留在旧方向）
    trail:  路径骨骼（转弯时身体沿旧路径弯——移植 c3 的 Trail）
    cos_h/sin_h: 鱼头朝向的 cos/sin（体坐标变换用）
    """
    w, h = sprite["w"], sprite["h"]
    px = sprite["px"]
    al = sprite["a"]
    if h < 2 or w < 4:
        return

    iw = max(1, int(round(scale)))
    amp = h * SWIM_SCALE * max(0.05, effort)
    ph = phase * 57.2957795        # 转度，和源码一致

    # 逐列算 y 偏移：头不动，臀/尾按相位摆 + trail 路径弯曲
    for x in range(w):
        s = x / float(w - 1)       # 0=尾 1=头（精灵头在右）
        from_head = 1.0 - s        # 0=头 1=尾
        hips = math.sin(math.radians(ph - PHASE_HIPS)) * amp * 0.45
        tail = math.sin(math.radians(ph - PHASE_TAIL)) * amp
        # 头 0，中段用 hips，尾段用 tail（平滑过渡）
        if from_head < 0.45:
            bend = hips * (from_head / 0.45) * 0.5
        else:
            t = (from_head - 0.45) / 0.55
            bend = hips * (1 - t) * 0.5 + tail * t
        # 掉头时尾巴滞后：额外横移（限幅）
        bend += side_lag * from_head * h * 0.18
        # --- trail 路径弯曲（移植 c3）：转弯时旧骨节偏到体侧 ---
        if trail is not None and trail.n > 3:
            back = int(from_head * min(trail.n, 12))
            if back > 0:
                px0, py0 = trail.at(back)
                rx = px0 - cx
                ry = py0 - cy
                # 旋转到体坐标，取侧向分量
                bend += (-sin_h * rx + cos_h * ry) * 0.9 * from_head
        # 摆幅硬上限：不超过鱼高的 1/4，否则会把鱼撕碎
        lim = h * 0.25
        if bend > lim: bend = lim
        elif bend < -lim: bend = -lim

        shift = int(bend)
        sx = (w - 1 - x) if flip else x
        # 尾巴横向错位（源码 tail_shift）：后半段按尾相位左右摆
        tail_shift = 0
        if from_head > 0.62 and w >= 8:
            t = (from_head - 0.62) / 0.38
            tail_shift = int(math.sin(math.radians(ph - PHASE_TAIL)) *
                             max(1.0, w * 0.12) * t)
        for y in range(h):
            i = y * w + x
            if al[i] == 0:
                continue
            dy = y + shift
            # 绘制放大块
            for yy0 in range(iw):
                yy = int(cy - h * scale / 2) + dy * iw + yy0
                if not (0 <= yy < cv.h):
                    continue
                xx0 = int(cx - w * scale / 2) + (sx + tail_shift) * iw
                for xx0d in range(iw):
                    xx = xx0 + xx0d
                    if 0 <= xx < cv.w:
                        cv.px(xx, yy, px[i])
