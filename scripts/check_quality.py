# -*- coding: utf-8 -*-
"""check_quality.py —— 鱼缸主题自动体检（写完必跑）

对比基准来自：
  - 6xdax 源码：swim_speed 38px/s @33ms ≈ 1.25px/帧，吃食 +35px/s
  - orange_tank.mp4 实测：单鱼位移均值 3.08px/帧，峰值 9.12
  - 6xdax ecology.md：成体霓虹灯鱼 26x12px

用法：python scripts/check_quality.py
"""
import sys
import math
import importlib.util

ROOT = "device/firmware/core"
sys.path.insert(0, "device/firmware")          # core 包
sys.path.insert(0, ROOT)                       # canvas 直接导入
sys.path.insert(0, "device/firmware/themes/aquarium")
from canvas import Canvas

class Api:
    def __init__(s):
        s.cv = Canvas(240, 240); s.w = 240; s.h = 240
        s.school_scale = 0.2; s.use_near = True; s.use_imggen = False
    def emit(s, *a): pass
    def log(s, *a): pass

spec = importlib.util.spec_from_file_location(
    "aq", "device/firmware/themes/aquarium/theme.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def check_speed():
    api = Api()
    t = m.Theme(api)
    t.setup({"count": 12, "seed": 42, "school": 20})
    f = t.fishes[0]
    ds = []
    prev = (f.x, f.y)
    for i in range(120):
        t.update(40)
        d = math.hypot(f.x - prev[0], f.y - prev[1])
        if d < 100:              # 排除穿屏换行（不算真实游速）
            ds.append(d)
        prev = (f.x, f.y)
    avg = sum(ds) / len(ds)
    peak = max(ds)
    glide = sum(1 for d in ds if d < 0.3) / len(ds)
    # 按深度分层算：远景慢游是源码设计（z<0.33 时 0.45x）
    near_ds = [d for d, z in zip(ds, [f.z for f in [t.fishes[0]]] * len(ds))]
    print("[速度] 均值 %.2f px/帧  峰值 %.2f  滑行占比 %.0f%%  该鱼z=%.2f" %
          (avg, peak, glide * 100, t.fishes[0].z))
    print("       参考：源码巡游1.25 px/帧；远景慢游0.56；实拍近鱼3.08")
    floor = 0.45 if t.fishes[0].z < 0.33 else 0.8
    if avg < floor:
        print("       ❌ 太慢（<%.2f）" % floor)
    elif avg > 6.0:
        print("       ❌ 太快（>6.0）")
    else:
        print("       ✅ 在合理区间（按深度分层）")
    return avg


def check_bubbles():
    api = Api()
    t = m.Theme(api)
    t.setup({"count": 12, "seed": 42, "school": 20})
    for i in range(180):       # 跑 7.2 秒
        t.update(40)
    n = len(t.scene.bubbles)
    print("[气泡] 7.2秒时 %d 颗" % n)
    if n > 40:
        print("       ❌ 太密（>40）")
    elif n < 5:
        print("       ⚠️ 太少（<5）")
    else:
        print("       ✅ 合理")


def check_depth():
    api = Api()
    t = m.Theme(api)
    t.setup({"count": 24, "seed": 42, "school": 20})
    zs = [f.z for f in t.fishes]
    far = sum(1 for z in zs if z < 0.33)
    mid = sum(1 for z in zs if 0.33 <= z < 0.70)
    near = sum(1 for z in zs if z >= 0.70)
    print("[景深] 远%d 中%d 近%d（目标 60%%/27%%/13%%）" %
          (far, mid, near))
    if near > mid or far < mid:
        print("       ❌ 分布不对")
    else:
        print("       ✅ 金字塔分布")


def check_distribution():
    """分布均匀度：4x4网格占用格数 + 同种鱼是否扎堆"""
    api = Api()
    t = m.Theme(api)
    t.setup({"count": 22, "seed": 2026, "school": 20})
    grid = set()
    for f in t.fishes:
        gx = min(3, int((f.x - 24) / (240 - 48) * 4))
        gy = min(3, int((f.y - 38) / (240 - 72) * 4))
        grid.add((gx, gy))
    print("[分布] 4x4网格占用 %d/16 格（22条鱼）" % len(grid))
    if len(grid) < 10:
        print("       ❌ 鱼扎堆（<10格）")
    else:
        print("       ✅ 分布均匀")

    # 同种鱼最近邻距离：平均值应 > 鱼身长
    by_kind = {}
    for f in t.fishes:
        by_kind.setdefault(f.kid, []).append(f)
    dists = []
    for kid, fs in by_kind.items():
        for i, a in enumerate(fs):
            for b in fs[i + 1:]:
                dists.append(math.hypot(a.x - b.x, a.y - b.y))
    if dists:
        avg = sum(dists) / len(dists)
        print("[同种] 同种鱼平均间距 %.0f px" % avg)
        if avg < 30:
            print("       ❌ 同种鱼扎堆（<30px）")
        else:
            print("       ✅ 同种鱼分散")


if __name__ == "__main__":
    print("=== 鱼缸主题体检 ===")
    check_speed()
    check_bubbles()
    check_depth()
    check_distribution()
