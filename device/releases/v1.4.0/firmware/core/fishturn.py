# -*- coding: utf-8 -*-
# core/fishturn.py —— 转弯姿态系统
#
# 复刻 6xdax/holocubic-cyber-aquarium 的 aquarium_fish_draw.h:26-87
#
# 关键（这是"鱼转身不假"的核心）：
#   1. 目标方向变了，不立刻翻面：600ms 用 smoothstep 把侧面压窄再展开
#   2. pitch 由速度方向算出（上限45°），慢下来时自动回正
#   3. 渲染时宽度 = 32% + 68% * easing，窄的时候走"侧面"画法

import math

TURN_MS = 600.0        # 掉头过渡时长（源码 turn_ms）


def _approach(cur, target, step):
    if cur < target:
        cur += step
        if cur > target:
            cur = target
    elif cur > target:
        cur -= step
        if cur < target:
            cur = target
    return cur


class FishTurn:
    """每条鱼一个实例。渲染时问它：现在该画多宽、倾斜多少、朝哪边。"""

    def __init__(self):
        self.side = 1.0          # -1..1，转向插值（-1=完全左，1=完全右）
        self.pitch = 0.0         # -45..45 度
        self.life = 0            # 0=空 1=活 2=死
        self.age = -1.0

    def update(self, fish, elapsed_ms, vx, vy):
        """每帧调。fish: Fish 对象；vx/vy: 实际速度（px/秒）"""
        if fish is None:
            self.life = 0
            return
        new_fish = (self.life == 0 or
                    (self.life == 1 and fish.age_seconds < self.age))
        target_side = 1.0 if fish.faces_right else -1.0
        target_pitch = 0.0

        if self.life == 1 or new_fish:
            # pitch 由速度方向算，慢下来自动回正（源码 pitch_limit=45）
            horizontal = abs(vx)
            speed = horizontal + abs(vy)
            if speed > 0.0:
                angle = math.degrees(math.atan2(vy, horizontal))
                if angle > 45.0: angle = 45.0
                elif angle < -45.0: angle = -45.0
                f = speed / 8.0
                if f > 1.0: f = 1.0
                target_pitch = angle * f
            # 运动方向：头永远朝实际游的方向（分离力不会造成倒游）
            target_side = 1.0 if fish.faces_right else -1.0

        if new_fish:
            self.pitch = target_pitch
            self.side = target_side
        else:
            self.pitch = _approach(self.pitch, target_pitch, elapsed_ms * 0.16)
            self.side = _approach(self.side, target_side,
                                  elapsed_ms * (2.0 / 260.0))   # 260ms 完成翻面，高速游不拖尾

        self.life = 1
        self.age = fish.age_seconds

    def pose(self, initial_facing=True):
        """返回 (pitch度, 宽度百分比, faces_right)"""
        if self.life == 0:
            return (0.0, 100, initial_facing)
        s = abs(self.side)
        if s > 1.0: s = 1.0
        easing = s * s * (3.0 - 2.0 * s)     # smoothstep
        width_pct = int(32.5 + 68.0 * easing)
        return (self.pitch, width_pct, self.side >= 0.0)
