# -*- coding: utf-8 -*-
# core/trail.py —— 鱼的路径骨骼（移植 cyber-aquarium-c3 的 Trail）
#
# 移植要点（原版 sim.h Trail）：
#   环形队列存鱼头历史位置；鱼转弯时身体沿旧路径弯曲。
#   原版用 cum 累计步长省 sqrt；我们 CAP=20 + 粗采样，MicroPython 预算内。
#
# 用法：
#   tr = Trail(); tr.push(x, y)        # 每帧调，内部按移动距离过滤
#   sx, sy = tr.at(back)               # back=0 最新，越大越旧（沿路径往回）

CAP = 20
PUSH_DIST2 = 3.0 * 3.0     # 移动 ≥3px 才记录一个骨节（覆盖 ~60px 历史路径）


class Trail:
    def __init__(self):
        self.x = [0.0] * CAP
        self.y = [0.0] * CAP
        self.head = 0            # 最新点的下标
        self.n = 0               # 有效点数

    def reset(self, x, y):
        for i in range(CAP):
            self.x[i] = x
            self.y[i] = y
        self.head = 0
        self.n = CAP

    def push(self, px, py):
        # 与最新点距离够远才记骨节
        dx = px - self.x[self.head]
        dy = py - self.y[self.head]
        if dx * dx + dy * dy < PUSH_DIST2:
            return
        self.head = (self.head + 1) % CAP
        self.x[self.head] = px
        self.y[self.head] = py
        if self.n < CAP:
            self.n += 1

    def at(self, back):
        """沿路径往回取第 back 个骨节（0=最新）"""
        j = (self.head - back + CAP * 2) % CAP
        return self.x[j], self.y[j]
