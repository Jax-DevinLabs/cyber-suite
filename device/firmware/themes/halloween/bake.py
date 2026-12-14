# -*- coding: utf-8 -*-
"""themes/halloween/bake.py —— 万圣节精灵烘焙（用鱼缸提炼的通用库 tools/sprite_bake.py）

产物：themes/halloween/hw.bin + hw_index.py
运行：python device/themes/halloween/bake.py
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "tools"))

from sprite_bake import (build_sprite, quad, cubic, ellipse_pts, disc_pts,
                         zigzag, rgb, pack_into)

OUT = HERE

# ---------------- 南瓜灯（橙，圆身 + 竖纹 + 三角眼 + 锯齿嘴 + 梗） ----------------
def draw_pumpkin(d, cx, cy, phase, mirror, r, g, b, dim):
    segs = []
    # 身体（扁圆，带竖向纹路收腰）
    body = disc_pts(0, 1, 13, 18)
    segs.append((body, 1))
    # 3 条竖纹
    for x0 in (-7, 0, 7):
        segs.append(([(x0, -11), (x0 * 1.15, 1), (x0, 13)], 1))
    # 梗（顶上扭曲）
    segs.append(([(-1, -12), (-2, -17), (1, -18), (3, -16)], 1))
    # 三角眼（镂空，用轮廓）
    segs.append(([(-8, -4), (-3, -4), (-5.5, 1), (-8, -4)], 1))
    segs.append(([(3, -4), (8, -4), (5.5, 1), (3, -4)], 1))
    # 锯齿嘴
    segs.append(([(-7, 5), (-4, 3), (-1, 6), (2, 3), (5, 6), (7, 4)], 1))
    return segs


# ---------------- 幽灵（飘布：圆头 + 波浪下摆，相位控制下摆飘动） ----------------
def draw_ghost(d, cx, cy, phase, mirror, r, g, b, dim):
    p = math.sin(phase * 1.0)
    # 头（圆弧）
    head = quad((-11, -4), (0, -18), (11, -4), 8)
    # 左右垂边
    left = [(x, y) for x, y in quad((-11, -4), (-13, 4), (-11, 11), 4)]
    right = [(x, y) for x, y in quad((11, -4), (13, 4), (11, 11), 4)]
    # 下摆：4 个尖角锯齿（幽灵飘带感），相位让尖角左右晃
    hem = [(-11, 9)]
    for i in range(4):
        x0 = -11 + i * 5.5
        hem.append((x0 + 1.4, 12.5 + p * 0.8))
        hem.append((x0 + 4.8, 7.5))
    hem.append((11, 9))
    segs = [(head, 1), (left, 1), (right, 1), (hem, 1)]
    # 眼睛（两点）
    segs.append(([(-4, -6), (-3, -6)], 1))
    segs.append(([(3, -6), (4, -6)], 1))
    # 嘴（小 O）
    segs.append((disc_pts(0, -1, 1.6, 6), 1))
    return segs


# ---------------- 蝙蝠（展翅：上缘弧形 + 下缘锯齿膜 + 翅骨） ----------------
def draw_bat(d, cx, cy, phase, mirror, r, g, b, dim):
    f = math.sin(phase * math.pi / 2) * 5.0    # 扇翅幅度
    segs = []
    # 身体（小椭圆）+ 头
    segs.append((disc_pts(0, 1, 3.0, 10), 1))
    segs.append((disc_pts(0, -3, 2.2, 8), 1))
    # 耳朵（两个小尖）
    segs.append(([(-2, -5), (-2.6, -8), (-0.6, -5.4)], 1))
    segs.append(([(2, -5), (2.6, -8), (0.6, -5.4)], 1))
    # 左翅：上缘弧（向外上扬，随 flap 上下）
    top_l = quad((-2, -2), (-9, -6 - f * 0.8), (-15, -1 - f), 4)
    # 下缘锯齿膜（往回走）
    bot_l = [(-15, -1 - f), (-12, 2 - f * 0.5), (-10, -0.5 - f * 0.7),
             (-8, 2.5 - f * 0.3), (-6, 0.5 - f * 0.5), (-4, 3), (-2, 1)]
    segs.append((top_l + bot_l, 1))
    # 右翅（镜像）
    top_r = quad((2, -2), (9, -6 - f * 0.8), (15, -1 - f), 4)
    bot_r = [(15, -1 - f), (12, 2 - f * 0.5), (10, -0.5 - f * 0.7),
             (8, 2.5 - f * 0.3), (6, 0.5 - f * 0.5), (4, 3), (2, 1)]
    segs.append((top_r + bot_r, 1))
    # 翅骨（两段）
    segs.append(([(-2, -1), (-9, -4 - f * 0.6), (-13, 0 - f * 0.8)], 1))
    segs.append(([(2, -1), (9, -4 - f * 0.6), (13, 0 - f * 0.8)], 1))
    return segs


# ---------------- 墓碑（贴底静态，单帧无相位） ----------------
def draw_grave(d, cx, cy, phase, mirror, r, g, b, dim):
    # 圆顶碑身
    body = quad((-9, 10), (-9, -6), (0, -11), 6) + quad((0, -11), (9, -6), (9, 10), 6)
    body.append((-9, 10))
    # 十字 / RIP 刻字（竖横）
    segs = [(body, 1),
            ([(0, -6), (0, 2)], 1),
            ([(-3, -3), (3, -3)], 1),
            ([(-6, 6), (6, 6)], 1)]
    return segs


def main():
    build_sprite(draw_pumpkin, rgb(255, 138, 30), phases=2, mirrors=(1,),
                 out_dir=OUT, key_prefix="pkn", w=52, h=44, preview=True)
    build_sprite(draw_ghost, rgb(200, 230, 255), phases=6, mirrors=(1, -1),
                 out_dir=OUT, key_prefix="gho", w=52, h=44, preview=True)
    build_sprite(draw_bat, rgb(190, 120, 255), phases=6, mirrors=(1, -1),
                 out_dir=OUT, key_prefix="bat", w=52, h=44, preview=True)
    build_sprite(draw_grave, rgb(140, 150, 170), phases=1, mirrors=(1,),
                 out_dir=OUT, key_prefix="grv", w=52, h=44, preview=True)

    # 合并成一个 hw.bin（板子只 readinto 一次）
    import sprite_bake as SB
    merged = bytearray()
    idx = {}
    for pfx in ("pkn", "gho", "bat", "grv"):
        b = open(os.path.join(OUT, pfx + ".bin"), "rb").read()
        base = len(merged)
        ns = {}
        exec(open(os.path.join(OUT, pfx + "_index.py"), encoding="utf-8").read(), ns)
        for k, (w2, h2, off, bx2, by2) in ns["SPRITES"].items():
            idx[k] = (w2, h2, off + base, bx2, by2)
        merged += b
        os.remove(os.path.join(OUT, pfx + ".bin"))
        os.remove(os.path.join(OUT, pfx + "_index.py"))
    open(os.path.join(OUT, "hw.bin"), "wb").write(merged)
    with open(os.path.join(OUT, "hw_index.py"), "w", encoding="utf-8") as f:
        f.write("# 自动生成：万圣节精灵索引\nSPRITES = {\n")
        for k, (w2, h2, off, bx2, by2) in sorted(idx.items()):
            f.write('    "%s": (%d, %d, %d, %d, %d),\n' % (k, w2, h2, off, bx2, by2))
        f.write("}\nSPR_SIZE = %d\n" % len(merged))
    print("[halloween] hw.bin %.1f KB, %d 帧" % (len(merged) / 1024.0, len(idx)))


if __name__ == "__main__":
    main()
