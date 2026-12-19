# -*- coding: utf-8 -*-
# themes/dunhuang_buddha/theme.py —— 敦煌壁画佛陀（母版 100% 像素复刻）
#
# 保真契约（2026.12.19 老板拍板的新管线，与 bikini 的"抽色相/提边缘"管线彻底切割）：
#   1. 母版 buddha_dunhuang_240.png (240x240) → 1:1 RGB565 整帧 bin（黑=0，其余原色直转，
#      不缩放/不抽色相/不提边缘/不加色封顶）→ 屏幕坐标 = 母版坐标。
#   2. draw() 每帧整帧 `cv.buf[:] = master`（115200 字节一次拷贝），主体像素字节
#      与母版烘焙结果完全一致 —— 验收脚本对母版非黑区逐字节 diff 必须为 0。
#   3. 动效只画在母版黑区（master[i]==0 的像素）：佛光外圈呼吸光点、上浮光尘、
#      投喂供灯、敲击星芒。主体（佛陀/背光/莲座）一个字节都不动 → 100% 复刻成立。
#   4. 任何时刻若 bin 缺失/损坏 → 回退纯矢量线稿佛陀（简化版），主题不崩。
#
# 互动：feed 投喂供灯（黑区升起金色灯点）；tap 敲击（佛陀四周黑区闪星芒）；
#       reset 重置粒子。控制台参数：glowSpeed 光效速度 / particles 光尘密度。

import math
import random

W = H = 240
TWO_PI = 6.28318530718
MASTER_SIZE = W * H * 2


class Theme:
    no_clear = True       # draw() 自己整帧还原（整帧母版拷贝），主循环免清屏

    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.t = 0.0
        self.master = None
        self.parts = []
        self.lamps = []
        self.flash = 0.0
        self.glow_k = 1.0
        self.npart = 12

    # ---------------- 生命周期 ----------------
    def setup(self, cfg):
        self.t = 0.0
        self.flash = 0.0
        self.glow_k = max(0.0, min(4.0, float(cfg.get("glowSpeed", 100) or 100))) / 100.0
        self.npart = max(0, min(40, int(cfg.get("particles", 12) or 12)))
        # ---- 加载母版整帧 bin ----
        self.master = None
        try:
            _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
            if _d and not _d.startswith("/") and ":" not in _d[:3]:
                _d = "/" + _d
            _b = bytearray(MASTER_SIZE)
            _f = open(_d + "/master.bin", "rb")
            _n = _f.readinto(_b)
            _f.close()
            if _n == MASTER_SIZE:
                self.master = _b
        except Exception:
            pass
        if self.master is None:
            print("[buddha] master bin missing -> vector fallback")
        # ---- 光尘粒子（只在母版黑区显示，位置固定随机种子可复现）----
        random.seed(19)
        self.parts = []
        for i in range(self.npart):
            self.parts.append([random.uniform(0, W), random.uniform(0, H),
                               random.uniform(0.25, 0.9), random.uniform(0, TWO_PI)])
        self.lamps = []

    def update(self, dt):
        dt = dt * 0.001
        if dt <= 0.0:
            return
        self.t += dt
        k = self.glow_k
        for p in self.parts:
            p[1] -= dt * 14.0 * k * p[2]
            p[0] += math.sin(self.t * 0.7 * k + p[3]) * dt * 4.0 * k
            if p[1] < -2.0:
                p[1] = H + 2.0
                p[0] = random.uniform(0, W)
            if p[0] < -2.0:
                p[0] = W + 2.0
            elif p[0] > W + 2.0:
                p[0] = -2.0
        for lp in self.lamps:
            lp[1] -= dt * 10.0 * k
            lp[0] += math.sin(self.t * 1.1 * k + lp[3]) * dt * 3.0 * k
        self.lamps = [lp for lp in self.lamps if lp[1] > -3.0]
        if self.flash > 0.0:
            self.flash -= dt * 1.6

    # ---------------- 绘制 ----------------
    def _put(self, fb, x, y, c):
        """只在母版黑区写像素（主体字节绝不改动）——保真核心。"""
        xi = int(x)
        yi = int(y)
        if xi < 0 or xi >= W or yi < 0 or yi >= H:
            return
        i = (yi * W + xi) * 2
        m = self.master
        if m[i] or m[i + 1]:
            return
        fb[i] = c >> 8
        fb[i + 1] = c & 0xFF

    def draw(self, cv):
        fb = cv.buf
        m = self.master
        if m is not None:
            # 整帧 1:1 拷贝：主体像素 = 母版像素，逐字节一致
            fb[:] = m
            # 佛光外圈呼吸光点（只在黑区）
            s = math.sin(self.t * 0.9 * self.glow_k)
            if s > 0.2:
                cx, cy = 120.0, 104.0
                r = 108.0 + s * 3.0
                for i in range(24):
                    a = i * TWO_PI / 24.0 + self.t * 0.05 * self.glow_k
                    self._put(fb, cx + math.cos(a) * r, cy + math.sin(a) * r,
                              0xFBE0 if (i & 1) else 0xFFE0)   # 青 / 金
            # 上浮光尘
            for p in self.parts:
                self._put(fb, p[0], p[1], 0xFFE0 if p[2] > 0.6 else 0xFBE0)
            # 供灯
            for lp in self.lamps:
                self._put(fb, lp[0], lp[1], 0xFFE0)
                self._put(fb, lp[0] + 1, lp[1], 0xFBE0)
                self._put(fb, lp[0] - 1, lp[1], 0xFBE0)
            # 敲击星芒（佛陀四周黑区）
            if self.flash > 0.0:
                a = 0xFFE0
                for i in range(8):
                    ang = i * TWO_PI / 8.0
                    self._put(fb, 120 + math.cos(ang) * 116, 120 + math.sin(ang) * 116, a)
        else:
            # ---- 矢量回退（无 bin 时也能跑）----
            cv.clear(0)
            for r in range(100, 60, -8):
                cv.circle(120, 96, r, cv.rgb(20, 90, 90))
            cv.circle(120, 78, 15, cv.rgb(255, 210, 110))
            for y in range(100, 200, 4):
                cv.line(120 - (y - 100) // 2, y, 120 + (y - 100) // 2, y,
                        cv.rgb(200, 160, 60))

    # ---------------- 互动 ----------------
    def command(self, cmd):
        t = cmd.get("t")
        if t == "feed":
            random.seed(int(self.t * 1000) & 0xFFFF)
            for i in range(4):
                self.lamps.append([random.uniform(40, 200), H + 2.0,
                                   random.uniform(0.5, 1.0), random.uniform(0, TWO_PI)])
        elif t == "tap":
            self.flash = 1.0
        elif t == "reset":
            self.lamps = []
            self.flash = 0.0
            self.t = 0.0

    def state(self):
        return {"theme": "dunhuang_buddha", "master": 1 if self.master is not None else 0,
                "dust": len(self.parts), "lamps": len(self.lamps)}
