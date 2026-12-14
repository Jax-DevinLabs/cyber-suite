# -*- coding: utf-8 -*-
# themes/aquarium/theme.py —— 赛博鱼缸（骨架驱动版）
#
# 三层结构（这就是"不呆板"的骨架）：
#   ① 骨架层  脊柱 8 节点，由推进函数算出侧向偏移
#   ② 参数层  每种鱼 = 推进方式 + 频率 + 幅度 + 转向率 + idle 占比
#   ③ 外形层  沿脊柱铺"带厚度的缎带"，尾鳍/胸鳍单独画
#
# 4 种推进方式：
#   0 tailWiggle 尾摆（霓虹灯鱼、金鱼）
#   1 finFlap    胸鳍滑翔（神仙鱼）
#   2 bodyWave   全身 S 波（海鳗）
#   3 jet        脉冲喷气（河豚）
#
# 调试：params.debug=1 只画骨架线（火柴人模式），用来单独调动作、不看美术。

import math
import random
import near_sprites as NS
import lod_sprites as LS
from core.projector import Projection, project
from core.fishturn import FishTurn
from core.trail import Trail
from generated.sprites import SPRITES_MID, SPRITES_FAR
from core import gen_sprite
from core import swim
from core import scene as SCENE
from generated.sprites import SPRITES as GEN_SPRITES, SWIM_FRAMES

# ---- 推进方式 ----
P_TAIL, P_FIN, P_WAVE, P_JET = 0, 1, 2, 3

# ---- 鱼种参数表：换鱼 = 换这张表 ----
# ---- 首批 6 种小鱼（成体均 ≤5cm，nano fish）----
KINDS = {
    "neon": {                       # 红绿灯 3-4cm：蓝绿荧光带 + 红尾
        "name": "红绿灯", "L": 16, "W": 0.15, "amp": 2.2, "freq": 0.48,
        "push": P_TAIL, "spd": 2.0, "turn": 0.150, "idle": 0.05,
        "school": 0.85, "layer": 0.34, "mark": "neon",
        "c": (90, 205, 255), "c2": (20, 60, 150), "style": "ribbon",
    },
    "rummy": {                      # 红鼻剪刀 4-5cm：群游最紧密，红头 + 黑白尾
        "name": "红鼻剪刀", "L": 20, "W": 0.17, "amp": 2.0, "freq": 0.44,
        "push": P_TAIL, "spd": 1.9, "turn": 0.170, "idle": 0.03,
        "school": 1.00, "layer": 0.45, "mark": "rummy",
        "c": (215, 228, 240), "c2": (40, 60, 85), "style": "ribbon",
    },
    "cardinal": {                   # 宝莲灯 4-5cm：整条红腹压着蓝带
        "name": "宝莲灯", "L": 18, "W": 0.16, "amp": 2.2, "freq": 0.45,
        "push": P_TAIL, "spd": 1.95, "turn": 0.155, "idle": 0.05,
        "school": 0.90, "layer": 0.42, "mark": "cardinal",
        "c": (95, 150, 255), "c2": (20, 40, 120), "style": "ribbon",
    },
    "zebra": {                      # 斑马鱼 4-5cm：蓝金横纹，爱冲刺
        "name": "斑马鱼", "L": 20, "W": 0.15, "amp": 2.6, "freq": 0.56,
        "push": P_TAIL, "spd": 2.2, "turn": 0.165, "idle": 0.02,
        "school": 0.70, "layer": 0.26, "mark": "zebra",
        "c": (150, 200, 255), "c2": (30, 70, 140), "style": "ribbon",
    },
    "wcm": {                        # 白云金丝 3-4cm：中国原生，金纵带 + 红臀鳍
        "name": "白云金丝", "L": 16, "W": 0.14, "amp": 2.1, "freq": 0.42,
        "push": P_TAIL, "spd": 1.75, "turn": 0.140, "idle": 0.08,
        "school": 0.75, "layer": 0.52, "mark": "gold",
        "c": (255, 210, 95), "c2": (150, 80, 20), "style": "ribbon",
    },
    "pea": {                        # 巧克力娃娃 ~2.5cm：脉冲喷气，独来独往
        "name": "巧克力娃娃", "L": 12, "W": 0.42, "amp": 1.0, "freq": 0.16,
        "push": P_JET, "spd": 1.1, "turn": 0.090, "idle": 0.45,
        "school": 0.10, "layer": 0.68, "mark": "spots",
        "c": (235, 200, 110), "c2": (110, 70, 30), "style": "disc",
    },
}

KIND_IDS = ("neon", "rummy", "cardinal", "zebra", "wcm", "pea")
# 群游权重顺序（生成鱼群时按比例铺），红鼻剪刀/红绿灯占大头
SCHOOL_MIX = (("rummy", 3), ("neon", 3), ("cardinal", 2),
              ("zebra", 2), ("wcm", 2), ("pea", 1))


def _off(pts, j, d, ch, sh):
    """脊柱上第 j 个节点，向体侧偏移 d 像素"""
    return int(pts[j][0] - sh * d), int(pts[j][1] + ch * d)


def _norm(a):
    while a > math.pi:
        a -= 6.2831853
    while a < -math.pi:
        a += 6.2831853
    return a


class Fish:
    def __init__(self, api, kid, x, y):
        self.api = api
        self.k = KINDS[kid]
        self.kid = kid
        self.cv = api.cv
        # 个体差异（这一步让"一群鱼"而不是"一条鱼复制 20 次"）
        self.size = random.uniform(0.82, 1.20)
        self.L = self.k["L"] * self.size
        self.spd_mul = random.uniform(0.78, 1.24)
        self.turn_mul = random.uniform(0.85, 1.18)
        self.x = float(x); self.y = float(y)
        self.heading = random.uniform(0, 6.2831853)
        self.phase = random.uniform(0, 6.2831853)
        self.wander = random.uniform(0, 6.2831853)
        # 源码式巡游目标点：到了就重选（无序感来源）
        self.dest_x = self.x + random.uniform(-60, 60)
        self.dest_y = self.y + random.uniform(-20, 20)
        # 路径骨骼（c3 Trail）：转弯时身体沿旧路径弯
        self.trail = Trail()
        self.trail.reset(self.x, self.y)
        self.hunger = random.uniform(0.2, 0.9)
        self.idle_t = random.uniform(0, 60)
        self.state = 0                      # 0=cruise 1=idle 2=dash
        self.state_t = random.uniform(20, 90)
        self.jet_t = random.uniform(0, 40)
        self.mouth = 0
        # 推进脉冲：每条鱼独立相位/周期，避免整缸同步冲刺
        self.thrust_ph = random.uniform(0, 6.2831853)
        self.thrust_rate = random.uniform(0.16, 0.26)   # 周期 24-39 帧
        self.burst = 0.25

        self.c_body = self.cv.rgb(*self.k["c"])
        self.c_dark = self.cv.rgb(*self.k["c2"])
        self.c_rim = self.cv.rgb(255, 255, 255)
        self.c_red = self.cv.rgb(255, 68, 68)
        self.c_gold = self.cv.rgb(255, 216, 92)
        self.c_ink = self.cv.rgb(18, 28, 42)
        self.near_pal = NS.palette(self.cv, kid)
        self.lod_pals = LS.palette(self.cv, kid, self.near_pal)
        # 深度：按实测金字塔分配 60% 远 / 27% 中 / 13% 近
        self.zv = random.uniform(-0.0035, 0.0035)
        roll = random.random()
        if roll < 0.70:      self.z = random.uniform(0.05, 0.33)
        elif roll < 0.92:    self.z = random.uniform(0.35, 0.70)
        else:                self.z = random.uniform(0.72, 1.0)
        self.de_t = 0.0            # DepthEvent：事件剩余时间
        self.de_from = self.z
        self.de_to = self.z
        self.de_cool = random.uniform(0, 60)
        self.ch = math.cos(self.heading)
        self.sh = math.sin(self.heading)
        # 源码式转向状态（FishTurn + 转向锁定 + 惯性速度）
        self.vx = 0.0
        self.vy = 0.0
        self.steering_right = self.heading < math.pi
        self.faces_right = self.steering_right
        self.turn_hold = 0.0
        self.age_seconds = 0.0
        self.turn_anim = FishTurn()

    def depth_lunge(self, stress=True):
        """受惊冲刺（c3 startDepthEvent）：sign 随机，dur 按距离"""
        if self.de_cool > 0.0 or self.de_t > 0.0:
            return
        self.de_cool = 120.0
        mag = 0.22 if stress else 0.14
        sign = 1.0 if random.random() < 0.5 else -1.0
        self.de_from = self.z
        self.de_to = max(0.08, min(1.0, self.z + sign * mag))
        dist = abs(self.de_to - self.de_from)
        self.de_dur = 14.0 + dist * 160.0
        self.de_t = self.de_dur

    # ---------------- 运动 ----------------
    def steer(self, dt_k, fishes, foods):
        """boids 三条：separation / alignment / cohesion，再加个体游荡、水层、找食、边界"""
        k = self.k
        cv = self.cv

        # 1) 源码式巡游：朝随机目标点游，到了重选（不是每帧正弦）
        ddx = self.dest_x - self.x
        ddy = self.dest_y - self.y
        if ddx * ddx + ddy * ddy < 36.0:
            # 全屏随机目标点 + 避开其他鱼（源码式：分群感在选点时产生）
            for _try in range(3):
                self.dest_x = random.uniform(12, cv.w - 12)
                self.dest_y = random.uniform(30, cv.h - 26)
                ok = True
                for o in fishes:
                    if o is self:
                        continue
                    ox = o.x - self.dest_x
                    oy = o.y - self.dest_y
                    if ox * ox + oy * oy < 22.0 * 22.0:
                        ok = False
                        break
                if ok:
                    break
            ddx = self.dest_x - self.x
            ddy = self.dest_y - self.y
            # （朝向由上面 steering_right 每帧同步，这里不再重复翻面）
        # 保留像素距离！源码 scale = speed/max(8, |d|)，归一化会除以8导致慢7倍
        dx = ddx
        dy = ddy

        # 2) 邻居统计（O(n)，用预存的 ch/sh，避免 O(n^2) 三角函数）
        ax = ay = 0.0
        cx = cy = 0.0
        cnt = 0.0
        sx = sy = 0.0
        R2 = 72.0 * 72.0
        for o in fishes:
            if o is self:
                continue
            ox = o.x - self.x
            oy = o.y - self.y
            d2 = ox * ox + oy * oy
            if d2 > R2 or d2 < 0.01:
                continue
            w = 1.0 if o.kid == self.kid else 0.12     # 同种抱得更紧
            ax += o.ch * w
            ay += o.sh * w
            cx += o.x * w
            cy += o.y * w
            cnt += w
            lim = (self.L + o.L) * 0.85
            if d2 < lim * lim:                         # separation
                inv = 1.0 / (d2 ** 0.5 + 0.5)
                sx -= ox * inv
                sy -= oy * inv

        school = k["school"] * getattr(self.api, "school_scale", 1.0)
        if foods and self.hunger > 0.25:
            school *= 0.25                             # 有吃的时候散开队形

        # 3) alignment：跟邻居对齐方向
        if cnt > 0 and school > 0.01:
            al = math.sqrt(ax * ax + ay * ay)
            if al > 0.001:
                dx += (ax / al) * school * 18.0
                dy += (ay / al) * school * 18.0
            # 4) cohesion：往群体质心靠（太近就不拉，免得挤成一团）
            ccx = cx / cnt - self.x
            ccy = cy / cnt - self.y
            cl = math.sqrt(ccx * ccx + ccy * ccy)
            if cl > 14.0:
                dx += (ccx / cl) * school * 8.0
                dy += (ccy / cl) * school * 8.0

        # 5) separation：每帧只做轻微避让（防重叠主力在"选目标点避开"）
        sl = math.sqrt(sx * sx + sy * sy)
        if sl > 0.001:
            dx += (sx / sl) * 4.0
            dy += (sy / sl) * 4.0

        # 6) 水层偏好（上层/中层/底层）
        dy += ((cv.h * k["layer"]) - self.y) * 0.04

        # 7) 找食：食物认领（源码 claimed[]）+ 视距随饥饿变化
        self.claimed_food = -1
        if foods and self.hunger > 0.25:
            sight = 55.0 + 52.0 * (1.0 - self.hunger)   # 越饿看得越远
            bd = sight * sight
            bx = by = 0.0
            found = False
            best_idx = -1
            for fi, f in enumerate(foods):
                if len(f) > 3 and f[3] != -1 and f[3] != id(self):
                    continue                            # 已被别的鱼锁定
                fx = f[0] - self.x
                fy = f[1] - self.y
                d2 = fx * fx + fy * fy
                if d2 < bd:
                    bd = d2; bx = fx; by = fy
                    found = True; best_idx = fi
            if found:
                foods[best_idx][3] = id(self)           # 认领
                self.claimed_food = best_idx
                fl = math.sqrt(bx * bx + by * by) or 1.0
                dx += (bx / fl) * 30.0
                dy += (by / fl) * 30.0

        # 8) 边界
        m = 26
        if self.x < m:
            dx += 40.0
        elif self.x > cv.w - m:
            dx -= 40.0
        if self.y < m + 18:
            dy += 40.0
        elif self.y > cv.h - 22:
            dy -= 40.0

        want = math.atan2(dy, dx)

        # --- 源码式转向：1.1s 锁向 + 先减速再掉头 + 45° 爬升限制 ---
        # 意图方向（源码 swimTargetX）：目标点横向偏移大→直接朝那边；
        # 目标几乎正上/正下方→保持当前方向绕行获得高度
        self.turn_hold = max(0.0, self.turn_hold - dt_k)
        climb = abs(self.dest_y - self.y)
        turn_band = 13.0 + min(12.0, climb * 0.08)
        if abs(self.dest_x - self.x) > turn_band:
            want_right = (self.dest_x - self.x) > 0
        else:
            want_right = self.steering_right      # 绕行：保持当前朝向
        if want_right != self.steering_right and self.turn_hold <= 0:
            self.steering_right = want_right
            self.faces_right = want_right      # 朝向=意图，每帧同步
            self.turn_hold = 0.45 / 0.04        # 防抖锁向（全屏目标点下 0.45s 足够）

        # 速度按方向余弦分配：鱼斜着直奔目标点（真实三维游动，不再横向全速）
        lateral = math.sqrt(dx * dx + dy * dy)
        if lateral < 1.0:
            lateral = 1.0
        depth_speed = 0.45 + 0.55 * self.z      # 远景慢，近景快
        speed = k["spd"] * self.spd_mul * self._speed_scale() * 1.8 * depth_speed
        dir_x = dx / lateral
        dir_y = dy / lateral
        target_vx = dir_x * speed
        target_vy = dir_y * speed * 0.85   # 垂直略收敛，像鱼不像直升机
        # 源码：顺向响应4.0，逆向响应2.2（掉头先减速）
        resp = 4.0 if self.steering_right == (self.vx >= 0) else 2.2
        self.vx += (target_vx - self.vx) * min(1.0, resp * 0.35 * dt_k)
        self.vy += (target_vy - self.vy) * min(1.0, 4.0 * 0.35 * dt_k)
        # 硬限幅：转向时 vx 目标翻转，插值不能出现跳变
        vmax = 12.0
        if self.vx > vmax: self.vx = vmax
        elif self.vx < -vmax: self.vx = -vmax
        if self.vy > vmax: self.vy = vmax
        elif self.vy < -vmax: self.vy = -vmax
        # 鱼不会倒退游：速度符号与朝向强绑定（分离力只能让它减速让开）
        if self.faces_right:
            if self.vx < 0.25: self.vx = 0.25
        else:
            if self.vx > -0.25: self.vx = -0.25

        prev_x = self.x; prev_y = self.y
        self.x += self.vx * dt_k
        target_y = prev_y + self.vy * dt_k
        rise = max(abs(self.x - prev_x) * 1.4, 2.0)   # 垂直保底2px/帧：目标在正下方也能爬
        self.y = prev_y + max(-rise, min(rise, target_y - prev_y))
        self.vx = (self.x - prev_x) / max(dt_k, 0.001)
        self.vy = (self.y - prev_y) / max(dt_k, 0.001)
        # （朝向由意图驱动，不再跟随 vx）
        self.trail.push(self.x, self.y)   # 路径骨骼：转弯时身体沿旧路径弯

        # 6) 速度：脉冲推进（爆发—滑行），实测参考 docs/景深复刻规范 §5
        self.thrust_ph += self.thrust_rate * dt_k
        if self.thrust_ph > 6.2831853:
            self.thrust_ph -= 6.2831853
        sv = math.sin(self.thrust_ph)
        if sv > 0.55:
            self.burst = 1.6              # 冲刺 3-5 帧
        elif sv > 0:
            self.burst = 1.15             # 过渡
        else:
            self.burst = 0.70             # 滑行 10+ 帧

        v = k["spd"] * self.spd_mul * self._speed_scale() * self.burst

        # 河豚额外脉冲喷气
        if k["push"] == P_JET:
            self.jet_t -= dt_k
            if self.jet_t <= 0:
                self.jet_t = random.uniform(26, 48)
                v *= 3.0
            else:
                v *= 0.35

        self.age_seconds += dt_k * 0.04
        self.hunger = min(1.0, self.hunger + 0.00035 * dt_k)

        # 穿屏游动：游出边缘从对边出现，速度不变，目标点同步平移
        wrap = 14.0
        if self.x < -wrap or self.x > cv.w + wrap:
            self.depth_lunge(stress=True)      # 穿屏=受惊
        if self.x < -wrap:
            self.x += cv.w + 2 * wrap
            self.dest_x += cv.w + 2 * wrap
            self.trail.reset(self.x, self.y)   # 穿屏后路径重置（防残影）
        elif self.x > cv.w + wrap:
            self.x -= cv.w + 2 * wrap
            self.dest_x -= cv.w + 2 * wrap
            self.trail.reset(self.x, self.y)
        if self.y < 24:            # 上下还是软反弹（鱼不在天上/床下游）
            self.y = 24.0; self.vy = abs(self.vy) * 0.5
            self.dest_y = random.uniform(30, 90)
        elif self.y > cv.h - 22:
            self.y = cv.h - 22.0; self.vy = -abs(self.vy) * 0.5
            self.dest_y = random.uniform(60, cv.h - 60)

        # 8) DepthEvent：平时 z 不动；受惊（喂食/撞墙）时朝或离镜头冲刺
        self.de_cool = max(0.0, self.de_cool - dt_k)
        if self.de_t > 0.0:
            self.de_t = max(0.0, self.de_t - dt_k)
            e_p = 1.0 - self.de_t / max(0.01, self.de_dur)
            e = e_p * e_p * (3.0 - 2.0 * e_p)         # smoothstep
            self.z = self.de_from + (self.de_to - self.de_from) * e
        elif self.zv != 0.0:
            self.zv = 0.0

        # 9) 摆动相位：频率随体型（大鱼摆得慢）
        self.phase += k["freq"] * (0.35 + 0.85 * self.burst) * (0.9 + 0.25 * (1.0 - self.size)) * dt_k
        if self.mouth > 0:
            self.mouth -= dt_k

        # 9) 吃食判定
        for f in foods[:]:
            if len(f) > 3 and f[3] != -1 and f[3] != id(self):
                continue
            dx = f[0] - self.x; dy = f[1] - self.y
            if dx * dx + dy * dy < 36:
                foods.remove(f)
                self.hunger = max(0.0, self.hunger - 0.45)
                self.mouth = 8
                self.dest_x = self.x + random.uniform(-70, 70)
                self.dest_y = max(34, min(self.cv.h - 30, self.y + random.uniform(-25, 25)))

    def _speed_scale(self):
        return getattr(self, "spd_scale", 1.0)

    # ---------------- 骨架 ----------------
    def spine(self, n=8):
        """返回脊柱节点（屏幕坐标）。推进方式不同，波形不同。"""
        k = self.k
        h = self.heading
        ch = math.cos(h); sh = math.sin(h)
        pts = []
        push = k["push"]
        amp = k["amp"] * self.size * (0.35 + 0.85 * getattr(self, "burst", 1.0))
        ph = self.phase
        for i in range(n):
            s = i / float(n - 1)
            if push == P_TAIL:
                off = amp * (s ** 2.2) * math.sin(ph - 2.4 * s)
            elif push == P_FIN:
                off = amp * 0.20 * (s ** 2) * math.sin(ph * 1.4)
            elif push == P_WAVE:
                off = amp * math.sin(ph - 6.2831853 * 1.15 * s)
            else:  # P_JET
                off = amp * 0.5 * (s ** 2) * math.sin(ph * 0.7)
            bx = self.x - ch * s * self.L
            by = self.y - sh * s * self.L
            pts.append((bx - sh * off, by + ch * off))
        return pts

    # ---------------- 绘制 ----------------
    def draw(self, cv, debug=False, cols=None, c_node=0):
        # 近档点阵模式：直接贴图 + 亮边（不走几何体）
        if getattr(self.api, "use_near", False) and not debug:
            self._draw_near_sprite(cv)
            return
        pts = self.spine(8)
        if debug:
            # 按推进方式分色：尾摆=琥珀 胸鳍=青 身体波=绿 脉冲=品红
            col = cols[self.k["push"]] if cols else cv.rgb(200, 220, 240)
            for i in range(len(pts) - 1):
                x0 = int(pts[i][0]); y0 = int(pts[i][1])
                x1 = int(pts[i + 1][0]); y1 = int(pts[i + 1][1])
                cv.line(x0, y0, x1, y1, col)
                cv.line(x0, y0 - 1, x1, y1 - 1, col)      # 2px 粗
            for px, py in pts:
                cv.disc(int(px), int(py), 1, c_node)       # 关节 3x3
            # 头：朝向箭头
            hx = int(self.x); hy = int(self.y)
            ch = math.cos(self.heading); sh = math.sin(self.heading)
            cv.disc(hx, hy, 2, col)
            cv.line(hx, hy, hx + int(ch * 5), hy + int(sh * 5), c_node)
            # 尾：末端朝向短线（看摆幅用）
            pe = pts[-1]; pp = pts[-2]
            cv.line(int(pe[0]), int(pe[1]), int(pe[0] + (pe[0] - pp[0]) * 2),
                    int(pe[1] + (pe[1] - pp[1]) * 2), col)
            return

        if self.k["style"] == "disc":
            self._draw_disc(cv, pts)
        else:
            self._draw_ribbon(cv, pts)
        if self.k["style"] != "disc":
            self._draw_tail(cv, pts)
        if self.k["push"] == P_FIN:
            self._draw_fins(cv, pts)
        self._markings(cv, pts)
        # 眼睛（球形鱼在 _draw_disc 里自己画）
        if self.k["style"] != "disc":
            h = self.heading; ch = math.cos(h); sh = math.sin(h)
            ex = int(self.x + ch * self.L * 0.16 - sh * self.L * 0.10)
            ey = int(self.y + sh * self.L * 0.16 + ch * self.L * 0.10)
            cv.px(ex, ey, self.c_rim)
            cv.px(ex + 1, ey, self.c_dark)

    def _draw_ribbon(self, cv, pts):
        """身体 = 沿脊柱叠一串圆。先整圈描边、再整体填色，否则会留一圈麻点。"""
        L = self.L
        R = L * self.k["W"]
        n = int(L / 1.15) + 4
        pl = len(pts)
        # --- pass 1：描边（整体轮廓）
        for i in range(n):
            s = i / float(n - 1)
            fi = s * (pl - 1)
            j = int(fi)
            if j >= pl - 1:
                j = pl - 2
            fr = fi - j
            x = int(pts[j][0] + (pts[j + 1][0] - pts[j][0]) * fr)
            y = int(pts[j][1] + (pts[j + 1][1] - pts[j][1]) * fr)
            r = R * (0.62 + 0.38 * math.sin(3.1415926 * min(1.0, s * 1.15))) * (1.0 - 0.70 * s)
            ir = int(r)
            if ir < 1:
                ir = 1
            cv.disc(x, y, ir + 1, self.c_dark)
        # --- pass 2：填体色
        for i in range(n):
            s = i / float(n - 1)
            fi = s * (pl - 1)
            j = int(fi)
            if j >= pl - 1:
                j = pl - 2
            fr = fi - j
            x = int(pts[j][0] + (pts[j + 1][0] - pts[j][0]) * fr)
            y = int(pts[j][1] + (pts[j + 1][1] - pts[j][1]) * fr)
            r = R * (0.62 + 0.38 * math.sin(3.1415926 * min(1.0, s * 1.15))) * (1.0 - 0.70 * s)
            ir = int(r)
            if ir < 1:
                ir = 1
            cv.disc(x, y, ir, self.c_body)
            if (i & 1) == 0 and ir >= 2:
                cv.px(x, y - ir + 1, self.c_rim)     # 背脊高光

    def _draw_disc(self, cv, pts):
        """河豚：球形身体（实心 + 深色轮廓）+ 尖刺"""
        r = int(self.L * self.k["W"])
        if r < 3: r = 3
        cx = int(self.x); cy = int(self.y)
        cv.disc(cx, cy, r, self.c_body)
        cv.circle(cx, cy, r + 1, self.c_dark)
        # 眼睛（球形身体单独定位，不套通用眼位）
        cv.px(cx + r // 2, cy - r // 3, self.c_rim)
        cv.px(cx + r // 2 + 1, cy - r // 3, self.c_dark)
        # 小嘴
        cv.px(cx + r + 1, cy + r // 4, self.c_dark)
        for a in range(0, 360, 40):
            ar = a * 0.01745
            cv.px(int(self.x + math.cos(ar) * (r + 2)), int(self.y + math.sin(ar) * (r + 2)), self.c_body)
        # 腹部横线
        cv.hline(int(self.x) - r // 2, int(self.y) + r // 2, r, self.c_dark)

    def _draw_near_sprite(self, cv):
        """按深度 z 选档投影：远 5x3 / 中 13x6 / 近 22x9"""
        if getattr(self.api, "use_imggen", False):
            # ImageGen 精灵 + 软件游动变形（头/臀/尾三段相位差）
            pitch, width_pct, face_r = self.turn_anim.pose(self.faces_right)
            scale = max(0.40, (0.28 + 1.05 * self.z) * (width_pct / 100.0))
            # 掉头时尾巴滞后：side 与 facing 不一致的程度
            side_lag = (self.turn_anim.side - (1.0 if face_r else -1.0)) * 0.5
            if self.kid == "neon":
                # 3 帧尾姿切帧（6xdax 预渲染帧思路）
                fi = int(self.phase / 6.2831853 * 3.0) % 3
                sp = SWIM_FRAMES[fi]
                gen_sprite.draw(cv, {"neon": sp}, "neon",
                                self.x, self.y + int(pitch / 14.0),
                                flip=not face_r, scale=scale)
            else:
                swim.draw_swimming(cv, GEN_SPRITES[self.kid],
                                   self.x, self.y + int(pitch / 14.0),
                                   phase=self.phase,
                                   effort=min(1.0, 0.35 + 0.45 * self.burst),
                                   flip=not face_r,
                                   scale=scale,
                                   side_lag=side_lag)
            return
        z = self.z
        # FishTurn：掉头时压成窄侧面（源码 32.5%-100%），俯仰跟着速度走
        pitch, width_pct, _face = self.turn_anim.pose(self.faces_right)
        face_r = self.faces_right                # 朝向=运动方向
        wf = width_pct / 100.0
        if z < 0.33:
            rows = LS.FAR[self.kid]
            pal = self.lod_pals["far"]
            w = int(7 + 5 * z / 0.33)      # 7-12 px（保住尾形）
            h = max(4, int(w * 0.50))
        elif z < 0.70:
            rows = LS.MID[self.kid]
            pal = self.lod_pals["mid"]
            w = int(15 + 7 * (z - 0.33) / 0.37)   # 15-22 px
            h = max(6, int(w * 0.46))
        else:
            rows = NS.NEAR[self.kid]
            pal = self.near_pal
            w = int(24 + 9 * (z - 0.70) / 0.30)  # 24-33 px
            h = max(8, int(w * 0.42))
        w = max(3, int(w * wf))
        flip = not face_r
        px = int(self.x) - (w if flip else 0) + (2 if flip else -2)
        py = int(self.y) - h // 2 + int(pitch / 14.0)
        # 近鱼轻微错层：同位置不会完全叠死（稳定哈希，不闪烁）
        if z >= 0.70:
            py += (hash(self.kid) % 3) - 1
        py += int(math.sin(self.phase) * (0.3 + 0.7 * self.burst))
        proj = Projection(px, py, w, h, flip)
        is_near = z >= 0.70
        project(cv, rows, pal, proj,
                halo=pal["h"] if is_near else None,
                glow=pal["edge"] if is_near else None,
                eye_guard=True)

    def _markings(self, cv, pts):
        """每种小鱼的识别特征：24px 内靠一条色带/一个斑就能认出是谁"""
        m = self.k["mark"]
        L = self.L
        ch = self.ch
        sh = self.sh
        if m == "neon":                       # 蓝绿纵带 + 红尾尖
            for j in range(1, 7):
                x, y = _off(pts, j, -L * 0.05, ch, sh)
                cv.px(x, y, self.c_rim)
            x, y = _off(pts, 7, 0, ch, sh)
            cv.px(x, y, self.c_red)
            cv.px(x + 1, y, self.c_red)
        elif m == "rummy":                    # 红头 + 黑白尾纹
            x, y = _off(pts, 0, 0, ch, sh)
            cv.disc(x, y, 2, self.c_red)
            for j in (6, 7):
                x, y = _off(pts, j, 0, ch, sh)
                cv.px(x, y, self.c_ink)
                cv.px(x, y + 1, self.c_rim)
        elif m == "cardinal":                 # 整条红腹线
            for j in range(1, 7):
                x, y = _off(pts, j, L * 0.07, ch, sh)
                cv.px(x, y, self.c_red)
        elif m == "zebra":                    # 蓝金横纹
            for j in (2, 4, 6):
                x0, y0 = _off(pts, j, -L * 0.13, ch, sh)
                x1, y1 = _off(pts, j, L * 0.13, ch, sh)
                cv.line(x0, y0, x1, y1, self.c_gold)
        elif m == "gold":                     # 金纵带 + 红臀鳍
            for j in range(1, 7):
                x, y = _off(pts, j, 0, ch, sh)
                cv.px(x, y, self.c_gold)
            for j in (5, 6):
                x, y = _off(pts, j, L * 0.09, ch, sh)
                cv.px(x, y, self.c_red)
        elif m == "spots":                    # 巧克力娃娃的黑斑
            for ddx, ddy in ((-3, -2), (3, 1), (0, 4), (-1, -5)):
                cv.px(int(self.x) + ddx, int(self.y) + ddy, self.c_ink)

    def _draw_tail(self, cv, pts):
        """尾鳍：从脊柱末端张开的两片扇形，带摆幅变化"""
        p_end = pts[-1]
        p_prev = pts[-2]
        dx = p_end[0] - p_prev[0]; dy = p_end[1] - p_prev[1]
        d = math.sqrt(dx * dx + dy * dy) or 1.0
        tx = dx / d; ty = dy / d
        px = -ty; py = tx
        L = self.L
        swing = math.sin(self.phase) * L * 0.10
        spread = L * (0.17 if self.k["push"] != P_FIN else 0.12)
        ln = L * (0.20 if self.k["push"] != P_FIN else 0.14)
        # 两片尾翼 + 中间填充
        ax = p_end[0] + tx * ln + px * (spread + swing)
        ay = p_end[1] + ty * ln + py * (spread + swing)
        bx = p_end[0] + tx * ln - px * (spread - swing)
        by = p_end[1] + ty * ln - py * (spread - swing)
        # 实心扇形：从尾根向两角之间铺 4 条线
        for q in (0.0, 0.33, 0.66, 1.0):
            cv.line(int(p_end[0]), int(p_end[1]),
                    int(ax * (1 - q) + bx * q), int(ay * (1 - q) + by * q),
                    self.c_body if q not in (0.33, 0.66) else self.c_dark)

    def _draw_fins(self, cv, pts):
        """神仙鱼：胸鳍上下轻扇（这就是它"滑翔感"的来源）"""
        h = self.heading
        ch = math.cos(h); sh = math.sin(h)
        cx = self.x - ch * self.L * 0.28
        cy = self.y - sh * self.L * 0.28
        flap = math.sin(self.phase * 2.0) * self.L * 0.10
        cv.line(int(cx), int(cy),
                int(cx - sh * (self.L * 0.14 + flap)), int(cy + ch * (self.L * 0.14 + flap)), self.c_body)
        cv.line(int(cx), int(cy),
                int(cx + sh * (self.L * 0.14 - flap)), int(cy - ch * (self.L * 0.14 - flap)), self.c_body)


class Theme:
    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.fishes = []
        self.foods = []
        self.t = 0
        self.debug = 0
        self.scene = SCENE.Scene(api.cv.w, api.cv.h,
                                 sprites=GEN_SPRITES if hasattr(api, "use_imggen") else None)

    def setup(self, cfg):
        cv = self.cv
        # 固定种子 + 群游开关：让 A/B 对比是"同一缸鱼，只差群游规则"
        random.seed(cfg.get("seed", 1234))
        self.api.school_scale = cfg.get("school", 100) / 100.0
        self.api.use_near = cfg.get("sprite", 0) == 1
        self.api.use_imggen = cfg.get("imggen", 0) == 1
        self.n_target = cfg.get("count", 24)
        self.spd_scale = cfg.get("speed", 12) / 12.0
        self.debug = cfg.get("debug", 0)
        self.c_skel = cv.rgb(70, 150, 190)
        self.skel_cols = (cv.rgb(255, 190, 60), cv.rgb(120, 220, 255),
                          cv.rgb(140, 255, 150), cv.rgb(255, 130, 240))
        self.c_node = cv.rgb(230, 250, 255)
        self.c_food = cv.rgb(255, 232, 150)
        self.c_food_d = cv.rgb(90, 70, 20)

        # 每种鱼一个"群心"：同种鱼在附近出生、朝向接近，第一帧就是一群
        if not hasattr(self, "seeds") or not self.seeds:
            self.seeds = {}
            # 群心按鱼种分布到缸的不同区域，避免全挤在一角
            zones = ((0.22, 0.28), (0.75, 0.30), (0.50, 0.55),
                     (0.25, 0.75), (0.78, 0.72), (0.50, 0.18))
            for (kid, _w), (zx, zy) in zip(SCHOOL_MIX, zones):
                self.seeds[kid] = (cv.w * zx, cv.h * zy,
                                   random.uniform(0, 6.2831853))

        seq = self._build_seq(self.n_target)
        if not self.fishes or len(self.fishes) != self.n_target or getattr(self, "_seq", None) != seq:
            self.fishes = []
            self._grid = []
            for kid in seq:
                self._spawn(kid)
        self._seq = seq

    def _build_seq(self, n):
        """随机洗牌：鱼种交错出生，避免同种聚堆"""
        pool = []
        for kid, w in SCHOOL_MIX:
            for _i in range(w):
                pool.append(kid)
        # Fisher-Yates 洗牌
        for i in range(len(pool) - 1, 0, -1):
            j = random.randint(0, i)
            pool[i], pool[j] = pool[j], pool[i]
        out = []
        for i in range(n):
            out.append(pool[i % len(pool)])
        return out

    def _spawn(self, kid):
        cv = self.cv
        sh0 = self.seeds[kid][2]
        # 4x4 网格均匀撒点：每格至多1条，格子顺序打乱（不再有群心）
        if not hasattr(self, "_grid") or not self._grid:
            self._grid = [(gx, gy) for gx in range(4) for gy in range(4)]
            for i in range(len(self._grid) - 1, 0, -1):
                j = random.randint(0, i)
                self._grid[i], self._grid[j] = self._grid[j], self._grid[i]
        if self._grid:
            gx, gy = self._grid.pop()
            cw = (cv.w - 48) / 4.0
            ch = (cv.h - 72) / 4.0
            x = 24 + gx * cw + random.uniform(cw * 0.12, cw * 0.88)
            y = 38 + gy * ch + random.uniform(ch * 0.12, ch * 0.88)
        else:
            x = random.uniform(24, cv.w - 24)
            y = random.uniform(38, cv.h - 34)
        if x < 12: x = 12.0
        elif x > cv.w - 12: x = cv.w - 12.0
        if y < 30: y = 30.0
        elif y > cv.h - 24: y = cv.h - 24.0
        f = Fish(self.api, kid, x, y)
        f.heading = sh0 + random.uniform(-0.30, 0.30)
        f.ch = math.cos(f.heading)
        f.sh = math.sin(f.heading)
        self.fishes.append(f)

    def update(self, dt):
        k = dt / 40.0
        if k <= 0: k = 1.0
        if k > 3: k = 3.0
        self.t += k
        self.scene.update(k, len(self.foods) > 0)
        for f in self.fishes:
            f.spd_scale = self.spd_scale
            f.ch = math.cos(f.heading)
            f.sh = math.sin(f.heading)
        for f in self.fishes:
            f.steer(k, self.fishes, self.foods)
            f.turn_anim.update(f, dt, f.vx, f.vy)
        # 饲料下沉
        for fd in self.foods[:]:
            fd[1] += 0.45 * k
            fd[0] += math.sin(self.t * 0.05 + fd[2]) * 0.25 * k
            if fd[1] > self.cv.h - 10:
                self.foods.remove(fd)

    def draw(self, cv):
        # 5层景深穿插（远近交替的核心 = 遮挡）：
        #   远鱼(小暗慢) → 礁石+后草 → 中鱼 → 河床+前草+气泡 → 近鱼(大亮快)
        far = [f for f in self.fishes if f.z < 0.33]
        mid = [f for f in self.fishes if 0.33 <= f.z < 0.70]
        near = [f for f in self.fishes if f.z >= 0.70]
        for f in far:                       # 1. 远景鱼（被礁石挡住）
            f.draw(cv, self.debug == 1, self.skel_cols, self.c_node)
        self.scene.draw_back(cv)            # 2. 礁石 + 后草
        self.scene.draw_surface(cv)         #    水面波纹
        for f in mid:                       # 3. 中景鱼（在礁石前、河床后）
            f.draw(cv, self.debug == 1, self.skel_cols, self.c_node)
        self.scene.draw_front(cv)           # 4. 河床 + 前草 + 气泡
        for f in near:                      # 5. 近景鱼（压在前景之上，最大最亮）
            f.draw(cv, self.debug == 1, self.skel_cols, self.c_node)
        for fd in self.foods:
            x = int(fd[0]); y = int(fd[1])
            cv.px(x, y, self.c_food)
            cv.px(x + 1, y, self.c_food_d)

    # ---------------- 交互 ----------------
    def command(self, cmd):
        t = cmd.get("t")
        if t == "feed":
            n = cmd.get("n", 10)
            cv = self.cv
            for _ in range(n):
                self.foods.append([random.uniform(20, cv.w - 20),
                                   random.uniform(40, 90),
                                   random.uniform(0, 6.28), -1])
            for f in self.fishes:
                f.hunger = min(1.0, f.hunger + 0.12)
                if random.random() < 0.40:
                    f.depth_lunge(stress=True)   # 投喂落水=受惊，部分鱼深度冲刺

    def state(self):
        near = sum(1 for f in self.fishes if f.z >= 0.70)
        mid = sum(1 for f in self.fishes if 0.33 <= f.z < 0.70)
        return {"fish": len(self.fishes), "food": len(self.foods),
                "near": near, "mid": mid, "far": len(self.fishes) - near - mid}

    def teardown(self):
        self.fishes = []
        self.foods = []
