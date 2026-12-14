# -*- coding: utf-8 -*-
"""追踪 orange_tank.mp4 里单条橙鱼的运动，量化"鱼到底怎么游"。

输出：
  - 每条鱼的 x/y 轨迹、速度、加速度、转向角速度
  - 身体长宽比随时间变化（摆尾 / 身体弯曲的代理指标）
  - 停顿段检测（真实鱼会滑行，不会匀速）
"""
import av
import numpy as np
from collections import defaultdict

SRC = "docs/refs/orange_tank.mp4"
START, END = 380, 480          # 分析这 100 帧（3.3 秒）
STEP = 1


def blobs(frame):
    """颜色分割橙鱼 → 连通域，返回 [(cx,cy,w,h,area,angle)]"""
    a = np.asarray(frame)[:, :, :3].astype(np.int16)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    m = (r > 125) & (r > g * 1.16) & (g > b * 1.12) & (b < 155)
    # 腐蚀-膨胀闭运算：填鱼身小洞；再轻度膨胀把断开的橙块连起来
    def shift(mm, dy, dx):
        out = np.zeros_like(mm)
        ys = slice(max(0, dy), mm.shape[0] + min(0, dy))
        xs = slice(max(0, dx), mm.shape[1] + min(0, dx))
        out[ys, xs] = mm[ys.start - dy:ys.stop - dy, xs.start - dx:xs.stop - dx]
        return out

    def dil(mm, rad):
        out = np.zeros_like(mm)
        for dy in range(-rad, rad + 1):
            for dx in range(-rad, rad + 1):
                out |= shift(mm, dy, dx)
        return out
    m = ~dil(~dil(m, 1), 1)      # 闭：填小洞
    m = dil(m, 1)                # 轻度膨胀连接
    # 简单连通域（4邻域，BFS，用数组当队列）
    seen = np.zeros_like(m)
    out = []
    H, W = m.shape
    ys, xs = np.nonzero(m)
    for y0, x0 in zip(ys, xs):
        if seen[y0, x0] or not m[y0, x0]:
            continue
        stack = [(y0, x0)]
        seen[y0, x0] = True
        pts = []
        while stack:
            y, x = stack.pop()
            pts.append((y, x))
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny, nx = y + dy, x + dx
                if 0 <= ny < H and 0 <= nx < W and m[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        if len(pts) < 6 or len(pts) > 600:
            continue
        py = np.array([p[0] for p in pts], float)
        px = np.array([p[1] for p in pts], float)
        cx, cy = px.mean(), py.mean()
        # 协方差主轴 → 朝向角（长轴方向）
        cov = np.cov(np.stack([px - cx, py - cy]))
        vals, vecs = np.linalg.eigh(cov)
        vx, vy = vecs[0, np.argmax(vals)], vecs[1, np.argmax(vals)]
        ang = np.arctan2(vy, vx)
        w = px.max() - px.min() + 1
        h = py.max() - py.min() + 1
        out.append((cx, cy, w, h, len(pts), ang))
    return out


def track():
    c = av.open(SRC)
    st = c.streams.video[0]
    tracks = {}          # id -> list of (frame, cx,cy,w,h,area,ang)
    last = {}
    next_id = 0
    for fi, fr in enumerate(c.decode(st)):
        if fi < START:
            continue
        if fi > END:
            break
        bs = blobs(fr.to_image())
        cur = {}
        for cx, cy, w, h, area, ang in bs:
            # 最近邻匹配上一帧
            best, bd = None, 9.0        # 30fps 下鱼不可能一帧跳 >9px
            for tid, (lx, ly, lw, lh) in last.items():
                d = ((cx - lx) ** 2 + (cy - ly) ** 2) ** 0.5
                if abs(w - lw) > 9 or abs(h - lh) > 9:   # 体型也要一致
                    continue
                if d < bd:
                    bd, best = d, tid
            if best is None:
                best = next_id
                next_id += 1
            cur[best] = (cx, cy, w, h, area, ang)
            tracks.setdefault(best, []).append((fi, cx, cy, w, h, area, ang))
        last = {tid: (v[0], v[1], v[3], v[4]) for tid, v in cur.items()}
    return tracks


def report(tracks):
    good = [(tid, t) for tid, t in tracks.items() if len(t) >= 30]
    good.sort(key=lambda kv: -len(kv[1]))
    print("追踪到 %d 条，其中连续 >=40 帧的 %d 条" % (len(tracks), len(good)))
    for tid, t in good[:4]:
        xy = np.array([[p[1], p[2]] for p in t])
        wh = np.array([[p[3], p[4]] for p in t])
        ang = np.array([p[6] for p in t])
        v = np.linalg.norm(np.diff(xy, axis=0), axis=1)
        dang = np.abs(np.diff(np.unwrap(ang)))
        ratio = wh[:, 0] / np.maximum(wh[:, 1], 1)
        print("\n--- 鱼#%d  %d帧  起点(%.0f,%.0f) 尺寸%.0fx%.0f ---"
              % (tid, len(t), xy[0, 0], xy[0, 1], wh[0, 0], wh[0, 1]))
        print("  位移 %.0fpx  平均速度 %.2f px/帧  峰值 %.2f  停顿帧(<0.3px) %d%%"
              % (np.linalg.norm(xy[-1] - xy[0]), v.mean(), v.max(),
                 int((v < 0.3).mean() * 100)))
        print("  速度波动(标准差) %.2f  转向角速度均值 %.1f°/帧 峰值 %.1f°/帧"
              % (v.std(), np.degrees(dang).mean(), np.degrees(dang).max()))
        print("  长宽比 %.2f±%.2f  范围 %.2f-%.2f  (摆尾代理指标)"
              % (ratio.mean(), ratio.std(), ratio.min(), ratio.max()))
        # 每隔 8 帧打印一次，看节奏
        line = []
        for k in range(0, len(t) - 1, 8):
            line.append("%.1f" % v[k])
        print("  速度序列(每8帧): " + " ".join(line[:22]))


if __name__ == "__main__":
    report(track())
