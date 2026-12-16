# -*- coding: utf-8 -*-
# themes/fireworks/theme.py —— 春节烟花：除夕村口舞狮
#
# v2.4.0 背景换 v4 + 舞狮下拉 + 烟花爆点放宽（老板反馈：狮子底下空了太多区域）：
#   背景：bg.bin 重烘焙自 bg_cny_v4.png——建筑缩小贴两边、空地加宽、地面区收薄。
#         240 缩放实测（评审 r6 复核）：地线 y148-156（核心≈151），前景台面霓虹线
#         y202-209，左牌坊建筑体 x2~83（右缘 83），右侧屋建筑体 x203~237（左缘 203），
#         两楼间建筑净空 x84~202（净宽 119），中央灯笼群 x103-145 垂到 y151，
#         内容最高点 y90，地面纹理底缘 y171（其下压黑，只留前台面线）
#   站位：LION_FEET_Y 175→205（脚踩前景台面霓虹线中心，实测脚底与线差 0.5px，
#         不悬空不顶底边）、LION_ACT_X 135→140（v2.4.1 评审校准：137 时狮身左缘
#         压牌坊右缘 ~2px，140 后狮身 x84.5~194.5 两侧净空全在空地内；
#         狮头顶 y≈109 压不到爆点区）
#   烟花：爆点上限 y≤55 放宽到 randint(28, 70)——仍在狮头顶 109 与灯笼顶 90
#         之上，x 保持全宽
#
# v2.3.2 背景换 v3 + 舞狮重校站位（老板反馈 v2 建筑位置不对，v3 回 v1 布局）：
#   背景：bg.bin 重烘焙自 bg_cny_v3.png——牌坊左侧 x37-511 / 侧屋右侧 x740-972，
#         240 缩放实测：地线 y150-155，左牌坊基座底 y≈171（x33-94），
#         右侧屋基座底 y≈175（x176-208），两楼空地 x103~171，内容最高点 y77
#   站位：LION_FEET_Y 215→175（脚踩两楼间空地前沿）、LION_ACT_X 134→135
#         （空地中心 ≈137，微左避开右侧屋），狮头顶 y≈79
#   烟花：天空更大，爆点上限收到 y≤55（狮头顶 y≈79 之上 24px），x 拉满全宽
#
# v2.3.1 背景换新 + 舞狮重校站位（老板反馈：建筑当陪衬、聚焦烟花和舞狮）：
#   背景：bg.bin 重烘焙自 bg_cny_v2.png——牌坊/侧屋缩到六成贴左右角落，
#         地面霓虹地线 y≈210，中部大空地，上 57% 天空纯净留给烟花
#   站位：LION_FEET_Y 226→215（地线略前）、LION_ACT_X 105→134（中部空地中心），
#         狮头顶 y≈119，烟花爆点上限收到 y≤106 仍在其上
#   烟花：爆点横向拉满全宽（x30~212）填充更大天空，9 种绽放逻辑不变
#
# v2.3.0 升级为「美工位图背景 + 舞狮贴片三帧表演动画」：
#   背景：bg.bin（240×240 RGB565，牌坊灯笼串+中式侧屋+地面空地，setup 一次读入）
#   舞狮：lion_a/b/c.bin 三帧贴片（站姿/迈步/作揖下蹲，统一缩放脚底对齐）
#         + _r 水平镜像帧（回程走位朝右，避免"倒着走"）
#         表演循环：右上进场的走入（a/b 交替）→ 站定 → 两次作揖 → 原地踏步
#         → 从右侧走出（镜像帧）→ 再正向进场，周期约 9.4s
#   烟花：v2.0.0 的 9 种绽放逻辑原样保留（爆点上限 y≤110，在狮头顶 y≈130 之上，
#         粒子/火箭画在舞狮贴片之前，狮子在最上层天然遮挡）
#   回退：任一 bin 缺失或读失败 → 整套回退 v2.0.0 纯代码矢量画法（老代码全保留）
#
# v2.0.0 按"先参考景、再分层程序化素材"重做（参考图见
# device/docs/refs/fireworks/除夕舞狮烟花参考.jpg）：
#   远景：夜空 14 颗暗星 + 8 颗会闪的星
#   中景：左侧村口牌坊（红柱春联/金匾/飞檐瓦楞/檐角鞭炮串/两盏红灯笼）
#         右侧村屋（飞檐瓦脊/暖光窗/拱门/两盏小灯笼）
#   地面：暗红舞台地面 + 地砖缝 + 散落彩屑
#   天上：9 种绽放方式的烟花（会自动轮换发射，也可手动点）
#         0 菊花 1 双色环 2 垂柳 3 土星环 4 心形 5 五角星
#         6 风车螺旋 7 银冠闪烁 8 二次爆裂（炸开后再散出 3 团小烟花）
#   地上：舞狮（布身波浪起伏、四腿对角步、狮头随步点头张嘴、偶尔腾空
#         跃起、走到边会原地转身）+ 提灯笼的虎头帽小朋友跟着跑
#
# 性能：静态景在 setup 里预渲染进 self.bg，每帧 cv.buf[:] = self.bg 还原
# （no_clear = True 让主循环跳过清屏）；三角函数全部走 64 点正弦查表 s64()。

import math
import random

TWO_PI = 6.28318
SIN64 = [math.sin(TWO_PI * i / 64.0) for i in range(64)]
HORIZON = 206

# ---- v2.4.0 舞狮贴片表演参数（新背景 bg_cny_v4：楼贴两边、空地加宽、地面收薄）----
# 新背景实测（240 缩放，评审 r6 复核）：地线 y148-156，前景台面霓虹线 y202-209，
# 左楼右缘 x83，右楼左缘 x203，两楼间建筑净空 x84~202（净宽 119），
# 中央灯笼群 x103-145 垂到 y151，内容最高点 y90，水印角已纯黑。
LION_FEET_Y = 205     # 脚底基线：前景台面霓虹线中心（地面区前缘 y203-207 取 205，
                      # 台面以下到画面底边为空，脚踩线即"踩实前缘不悬空"；
                      # 狮头顶 y≈109，低于烟花爆点上限 y≤70）
LION_ACT_X = 140.0    # 表演位（评审 r6 实测校准：x=137 时狮身左缘 x81.5 压牌坊
                      # 右缘 x83 两侧各 ~2px，右移到 140 后狮身占 x84.5~194.5，
                      # 左缘 >83、右缘 <203，两侧净空全在空地内；空地 x84~202
                      # 中心 143，140 仍近似居中）
LION_HOME_X = 252.0   # 进场起点（画面右侧外）
LION_GONE_X = 262.0   # 走出判定（完全离屏再切回进场）
LION_WALK_SPD = 62.0  # 走位速度 px/s（145px 走位 ≈ 2.3s，全场周期约 9.4s）
# 表演段时刻表：(持续秒, 段名) —— 站定→作揖×2→踏步→收势，共 4.6s
LION_ACT_SCHED = ((0.5, "a"), (0.7, "c"), (0.35, "a"), (0.7, "c"),
                  (0.45, "a"), (1.3, "tap"), (0.6, "a"))
LION_HOP_T = 0.55     # 手动跃起动画时长（秒）


def s64(a):
    return SIN64[int(a * 10.1859) & 63]


def poly(cv, pts, c, closed=False):
    prev = pts[0]
    for i in range(1, len(pts)):
        p = pts[i]
        cv.line(int(prev[0]), int(prev[1]), int(p[0]), int(p[1]), c)
        prev = p
    if closed:
        cv.line(int(prev[0]), int(prev[1]), int(pts[0][0]), int(pts[0][1]), c)


def fill_rect(cv, x, y, w, h, c):
    for yy in range(y, y + h):
        cv.hline(x, yy, w, c)


def fill_ellipse(cv, cx, cy, rx, ry, c):
    for dy in range(-ry, ry + 1):
        q = ry * ry - dy * dy
        if q <= 0:
            half = 0
        else:
            half = int(rx * math.sqrt(q) / ry)
        cv.hline(cx - half, cy + dy, half * 2 + 1, c)


def _mk_ell_rows(rx, ry):
    rows = []
    for dy in range(-ry, ry + 1):
        q = ry * ry - dy * dy
        if q <= 0:
            dx = 0
        else:
            dx = int(rx * (q ** 0.5) / ry)
        rows.append((dy, dx))
    return tuple(rows)


# 预展开椭圆扫描行：每行一条 viper cv.line（比 Python 循环的 hline 快一个量级）
ELL = {}
for _rx, _ry in ((16, 15), (15, 14), (14, 13), (13, 12), (12, 11), (12, 10), (11, 10), (10, 9), (9, 8), (7, 3), (7, 4), (7, 5),
                 (4, 2), (7, 7), (6, 6), (8, 5), (4, 5), (6, 7), (5, 6)):
    ELL[_rx * 32 + _ry] = _mk_ell_rows(_rx, _ry)

SPANS = []
for _r in range(0, 8):
    _rows = []
    for _dy in range(-_r, _r + 1):
        _q = _r * _r - _dy * _dy
        _dx = 0 if _q <= 0 else int(_q ** 0.5)
        _rows.append((_dy, _dx))
    SPANS.append(tuple(_rows))


def fell(cv, cx, cy, rx, ry, c):
    rows = ELL[rx * 32 + ry]
    for i in range(len(rows)):
        r = rows[i]
        cv.line(cx - r[1], cy + r[0], cx + r[1], cy + r[0], c)


def fdisc(cv, cx, cy, r, c):
    rows = SPANS[r]
    for i in range(len(rows)):
        rw = rows[i]
        cv.line(cx - rw[1], cy + rw[0], cx + rw[1], cy + rw[0], c)


def poly_l(cv, ox, oy, m, pts, c, closed=False):
    """浮点镜像折线（只在舞狮原地转身的十几帧里用）"""
    p0 = pts[0]
    ax = int(ox + m * p0[0])
    ay = int(oy + p0[1])
    for i in range(1, len(pts)):
        p = pts[i]
        bx = int(ox + m * p[0])
        by = int(oy + p[1])
        cv.line(ax, ay, bx, by, c)
        ax = bx
        ay = by
    if closed:
        p0 = pts[0]
        cv.line(ax, ay, int(ox + m * p0[0]), int(oy + p0[1]), c)


def pl_int(cv, ox, oy, pts, c, closed=False):
    """整数偏移折线：屏幕坐标都落在 0..240 → 命中 MicroPython 小整数缓存，零分配"""
    p0 = pts[0]
    ax = ox + p0[0]
    ay = oy + p0[1]
    for i in range(1, len(pts)):
        p = pts[i]
        bx = ox + p[0]
        by = oy + p[1]
        cv.line(ax, ay, bx, by, c)
        ax = bx
        ay = by
    if closed:
        cv.line(ax, ay, ox + p0[0], oy + p0[1], c)


def _ipts(pts):
    out = []
    for i in range(len(pts)):
        x = pts[i][0]
        y = pts[i][1]
        out.append((int(x + 0.5) if x >= 0 else int(x - 0.5),
                    int(y + 0.5) if y >= 0 else int(y - 0.5)))
    return tuple(out)


def _mir(pts):
    out = []
    for i in range(len(pts)):
        out.append((-pts[i][0], pts[i][1]))
    return tuple(out)


# ---- 舞狮（醒狮）造型：面朝 +x，原点 (ox,oy) 在两排腿中间的地面 ----
# 布身 5 个节点（脖颈 → 狮尾）：x / 上沿 y / 下沿 y（相对原点）
L_NX = (9, 0, -9, -17, -25)
L_NT = (-36, -40, -39, -36, -33)
L_NB = (-12, -11, -12, -15, -19)
# 四条腿：(x, 步态相位, 髋部 y, 膝弯方向 +1 前 / -1 后, 近侧 1 / 远侧 0)
L_LEGS = ((9, 0.0, -13, 1, 1), (4, 3.14159, -12, 1, 0),
          (-13, 0.15, -15, -1, 1), (-19, 3.29159, -17, -1, 0))
# 狮头鬃毛绒球（相对头心 dx, dy, r）
L_MANE = ((-17, -8, 6), (-19, 1, 6), (-17, 10, 5), (-12, 15, 4),
          (-6, -15, 5), (-13, -16, 5))
# 脖圈白毛绒球（相对原点 dx, dy, r）
L_RUFF = ((8, -36, 5), (5, -30, 5), (6, -24, 5), (9, -18, 4))

# ---- 小朋友：面朝 +x，原点 (ox,oy) 在脚底；两条腿 x/相位 ----
C_LEG_X = (-3, 3)
C_LEG_PH = (3.14159, 0.0)

# ---- 造型精灵（setup 预渲染，逐帧透明贴图）：尺寸与锚点 ----
L_SPR_W = 54
L_SPR_H = 56
L_SPR_AX = 28
L_SPR_AY = 32
C_BODY_W = 18
C_BODY_H = 22
C_BODY_AX = 9
C_BODY_AY = 29
C_HEAD_W = 22
C_HEAD_H = 25
C_HEAD_AX = 11
C_HEAD_AY = 15


def _flip_buf(buf, w, h):
    """水平翻转一张 RGB565 小图（朝左用的镜像精灵在 setup 里一次生成）"""
    out = bytearray(len(buf))
    rowb = w * 2
    for y in range(h):
        ro = y * rowb
        for x in range(w):
            i = ro + x * 2
            j = ro + (w - 1 - x) * 2
            out[j] = buf[i]
            out[j + 1] = buf[i + 1]
    return out


def _squish_buf(buf, w, h, ax, w2):
    """把 w 宽精灵以 ax 为锚水平压到 w2 宽（最近邻），返回 (buf, 锚点)"""
    out = bytearray(w2 * h * 2)
    ax2 = (ax * w2 + (w >> 1)) // w
    for y in range(h):
        ro = y * w * 2
        do = y * w2 * 2
        for dx in range(w2):
            sx = ax + ((dx - ax2) * w) // w2
            if sx < 0:
                sx = 0
            elif sx >= w:
                sx = w - 1
            out[do + dx * 2] = buf[ro + sx * 2]
            out[do + dx * 2 + 1] = buf[ro + sx * 2 + 1]
    return out, ax2


def blit_c(cv, cx, cy, spr, size):
    """把 size×size 的小精灵以 (cx,cy) 为中心透明贴上"""
    h = size >> 1
    cv.blit_key(cx - h, cy - h, spr, size, size)


class Theme:
    no_clear = True       # draw() 自己整帧还原背景，主循环免清屏

    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.t = 0.0

    # ---------------- 初始化 ----------------
    def setup(self, cfg):
        cv = self.cv
        self.density = int(cfg.get("density", 3) or 3)
        self.size = int(cfg.get("size", 22) or 22)
        self.trail = cfg.get("trail", 1)
        self.pscale = self.size / 20.0

        # ---- 配色：红/金/暖木 + 夜空 ----
        self.c_red = cv.rgb(255, 72, 70)
        self.c_red_m = cv.rgb(236, 108, 86)
        self.c_red_d = cv.rgb(152, 42, 38)
        self.c_gold = cv.rgb(255, 212, 100)
        self.c_gold_d = cv.rgb(138, 98, 38)
        self.c_amber = cv.rgb(255, 168, 68)
        self.c_amber_hi = cv.rgb(255, 226, 150)
        self.c_amber_d = cv.tint(self.c_amber, 0.45)
        self.c_pink = cv.rgb(255, 128, 188)
        self.c_cyan = cv.rgb(104, 206, 255)
        self.c_green = cv.rgb(108, 232, 138)
        self.c_purple = cv.rgb(190, 130, 255)
        self.c_white = cv.rgb(244, 246, 255)
        self.c_star_d = cv.tint(self.c_white, 0.45)
        self.c_star_d2 = cv.tint(self.c_white, 0.27)
        self.c_wood = cv.rgb(150, 100, 58)
        self.c_wood_hi = cv.rgb(198, 144, 84)
        self.c_tile = cv.rgb(86, 34, 28)
        self.c_tile_hi = cv.rgb(134, 60, 40)
        self.c_wall = cv.rgb(58, 36, 30)
        self.c_wall_d = cv.rgb(38, 22, 20)
        self.c_plaque = cv.rgb(28, 50, 88)
        self.c_ground = cv.rgb(126, 54, 48)
        self.c_ground_d = cv.rgb(40, 18, 20)
        self.c_ground_m = cv.rgb(72, 30, 30)
        self.c_win_dim = cv.rgb(118, 70, 26)
        self.c_face = cv.rgb(244, 200, 156)
        self.c_coal = cv.rgb(42, 34, 40)
        self.c_core = cv.rgb(255, 248, 224)

        # ---- 烟花 8 色 × 4 档亮度 ----
        bases = ((255, 82, 82), (255, 196, 92), (255, 232, 110), (255, 128, 200),
                 (104, 204, 255), (132, 255, 152), (204, 136, 255), (246, 246, 255))
        self.pal = []
        for (r, g_, b) in bases:
            c0 = cv.rgb(r, g_, b)
            self.pal.append((c0, cv.tint(c0, 0.78), cv.tint(c0, 0.52),
                             cv.tint(c0, 0.27)))

        # ---- 会闪的星 [x, y, 相位] ----
        random.seed(29)
        self.stars1 = []
        for i in range(8):
            x = random.randint(8, 232)
            y = random.randint(6, 100)
            if 100 < x < 150 and y > 86:      # 别压住牌坊檐口附近的烟花位
                y = y - 20
            self.stars1.append([x, y, random.uniform(0, 6.28)])

        # ---- 窗（动态烛火点在窗格里闪；建筑整体下移 20px）----
        self.wins = [(177, 186, 14, 14), (215, 186, 15, 14)]
        # 场景灯笼（动态画：挂绳支点 px,py → 灯心 cx,cy，半径 rx,ry，相位, 摆幅）
        # 牌坊下移 24px、村屋下移 20px，灯位跟着走
        self.lanterns = [
            (34, 176, 34, 193, 6, 7, 0.0, 3.0),
            (52, 176, 52, 193, 6, 7, 0.9, 3.0),
            (166, 170, 166, 181, 5, 6, 0.4, 2.0),
            (235, 170, 235, 181, 5, 6, 1.3, 2.0),
        ]

        # ---- v2.3.0 位图背景 + 舞狮贴片（逐项 try/except，任一缺失回退矢量画法）----
        self.bmp = None
        self.lspr = {}
        try:
            _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
            if _d and not _d.startswith("/") and ":" not in _d[:3]:
                _d = "/" + _d
            self.bmp = bytearray(self.cv.w * self.cv.h * 2)
            _f = open(_d + "/bg.bin", "rb")
            _n = _f.readinto(self.bmp)
            _f.close()
            if _n != len(self.bmp):
                raise OSError("bg.bin short read")
            import json
            _sz = json.load(open(_d + "/sizes.json"))
            for _k in ("lion_a", "lion_b", "lion_c",
                       "lion_a_r", "lion_b_r", "lion_c_r"):
                _w, _h = _sz[_k]
                _b = bytearray(_w * _h * 2)
                _f = open(_d + "/" + _k + ".bin", "rb")
                _n = _f.readinto(_b)
                _f.close()
                if _n != len(_b):
                    raise OSError(_k + " short read")
                self.lspr[_k] = (_w, _h, _b)
        except Exception:
            self.bmp = None
            self.lspr = {}

        if self.bmp is None:
            # 位图素材不齐 → v2.0.0 矢量画法（预渲染造型精灵 + 静态景）
            self._build_sprites()
            self._build_bg()
        else:
            # v2.4.2：位图模式也要画提灯笼小朋友（托举动作需要"托举者"），
            # 需要 _build_sprites 预渲染的 pom_* 小绒球精灵。
            # 注意 _build_sprites 会重置 self.lspr → 先备份贴片再恢复。
            _lspr_backup = self.lspr
            self._build_sprites()
            self.lspr = _lspr_backup

        # ---- 舞狮贴片表演状态机 ----
        self.lx = LION_HOME_X    # 脚底中心 x
        self.lmode = "enter"     # enter 走入 / act 表演 / exit 走出
        self.lt = 0.0            # 本阶段已进行秒数
        self.lfr = "lion_a"      # 当前贴片帧
        self.lbob = 0            # 本帧 y 起伏（走路颠步/站立呼吸）
        self.lift_t = 0.0        # 托举站立剩余帧（两条绘制路径共用）
        self.lhop = 0.0          # 手动跃起剩余秒数
        self.lbow_req = False    # 管理端「作揖」请求（走入中收到则就地开演）

        # ---- 烟花状态 ----
        self.parts = []        # [x,y,px,py,vx,vy,g,life,maxlife,ci,tw]
        self.flashes = []      # [x,y,life,ci]
        self.rockets = []      # [x,y,vy,ty,kind,ci]
        self.pending = []      # [delay,x,y,kind,ci,sc]
        self.next_kind = 0
        self.launch_t = 8.0

        # ---- 舞狮状态 ----
        self.lion_x = 132.0
        self.lion_dir = 1
        self.lion_ph = 0.0
        self.lion_hop = 0.0
        self.lion_hop_y = 0.0
        self.lion_tuck = 0.0
        self.lion_turn = 0.0
        self.lion_flip = False
        self.lion_blink = 0.0
        self.blink_wait = 90.0
        self.hop_cd = 30.0

        # 舞狮布身坐标缓存（预分配，避免每帧新建列表）
        self._xt = [0, 0, 0, 0, 0]
        self._yt = [0, 0, 0, 0, 0]
        self._yb = [0, 0, 0, 0, 0]
        self._ym = [0, 0, 0, 0, 0]

        # ---- 小朋友状态 ----
        self.child_x = 198.0
        self.child_dir = 1
        self.child_ph = 0.0
        self.child_hop = 0.0
        self.child_hop_y = 0.0
        self.c_blink = 0.0
        self.c_wait = 120.0

        # 开场先补三朵，第一帧就满
        self._spawn_burst(140, 48, 0, 1, 1.0)
        self._spawn_burst(204, 62, 1, 4, 1.0)
        self._spawn_burst(126, 64, 5, 1, 1.0)

    # ---------------- 静态景 ----------------
    def _build_bg(self):
        from core.canvas import Canvas
        w, h = self.cv.w, self.cv.h
        bg = Canvas(w, h)
        random.seed(23)
        for i in range(14):
            x = random.randint(4, 235)
            y = random.randint(4, 96)
            bg.px(x, y, self.c_star_d2 if (i & 3) == 0 else self.c_star_d)
        # 建筑整体下移：牌坊 +24px、村屋 +20px，把上方天空让给烟花。
        # 先在多 24 行的临时画布上按原坐标画，再用透明 blit 错位贴回；
        # 黑=透明，星星不会被覆盖；柱子/墙体原本画到画面底边，下移后依然到底。
        lay = Canvas(w, h + 24)
        self._gate(lay)
        bg.blit_key(0, 24, lay.buf, w, h + 24)
        lay.clear()
        self._house(lay)
        bg.blit_key(0, 20, lay.buf, w, h + 24)
        self.bg = bg.buf

    def _gate(self, bg):
        c_red = self.c_red
        c_red_m = self.c_red_m
        c_red_d = self.c_red_d
        c_gold = self.c_gold
        c_gold_d = self.c_gold_d
        # ---- 红柱 + 铜箍 + 春联金字（直通画面底边）----
        for px_ in (19, 61):
            fill_rect(bg, px_, 128, 7, 112, c_red_d)
            bg.vline(px_, 129, 111, c_red)
            bg.vline(px_ + 1, 129, 111, c_red_m)
            bg.vline(px_ + 6, 129, 111, c_red)
            for yy in (147, 189, 228):
                bg.hline(px_, yy, 7, c_gold_d)
            for yy in (154, 162, 170, 178, 185, 203, 211, 219):
                bg.hline(px_ + 2, yy, 3, c_gold)
        # ---- 下横梁 ----
        fill_rect(bg, 12, 146, 64, 6, c_red_d)
        bg.hline(12, 146, 64, c_red)
        bg.hline(12, 151, 64, c_red)
        for xx in range(18, 72, 9):
            bg.px(xx, 148, c_gold)
        # ---- 上横梁 ----
        fill_rect(bg, 8, 118, 72, 7, c_red_d)
        bg.hline(8, 118, 72, c_red)
        bg.hline(8, 124, 72, c_red)
        bg.hline(10, 121, 68, c_gold_d)
        for xx in range(14, 78, 10):
            bg.px(xx, 120, c_gold)
        # ---- 短柱 + 牌匾 ----
        bg.vline(28, 125, 21, c_red)
        bg.vline(60, 125, 21, c_red)
        fill_rect(bg, 31, 127, 27, 19, self.c_plaque)
        bg.hline(31, 127, 27, c_gold)
        bg.hline(31, 145, 27, c_gold)
        bg.vline(31, 128, 17, c_gold)
        bg.vline(57, 128, 17, c_gold)
        poly(bg, [(44, 131), (51, 136), (44, 142), (37, 136)], c_red, closed=True)
        bg.hline(42, 135, 5, c_gold)
        bg.px(44, 133, c_gold)
        bg.px(44, 138, c_gold)
        # ---- 飞檐屋顶：瓦面填色 ----
        for xx in range(6, 91):
            u = (xx - 48.0) / 42.0
            ytop = int(104.0 - 10.0 * (1.0 - u * u))
            if xx < 12:
                y1 = 104 + (xx - 6) * 2
            elif xx > 84:
                y1 = 104 + (90 - xx) * 2
            else:
                y1 = 117
            bg.vline(xx, ytop, y1 - ytop + 1, self.c_tile)
        # 瓦楞
        for xx in range(16, 82, 6):
            u = (xx - 48.0) / 42.0
            ytop = int(104.0 - 10.0 * (1.0 - u * u))
            bg.vline(xx, ytop + 2, 115 - ytop, self.c_tile_hi)
        # 屋脊 + 宝顶
        poly(bg, [(16, 104), (28, 98), (48, 94), (68, 98), (80, 104)], c_gold)
        bg.circle(48, 90, 2, c_gold)
        bg.px(48, 90, c_red)
        # 檐口（两端翘角）
        poly(bg, [(2, 107), (6, 112), (12, 117), (84, 117), (90, 112), (94, 107)], c_gold)
        bg.hline(12, 118, 73, self.c_red_d)
        bg.px(2, 106, c_red)
        bg.px(94, 106, c_red)
        bg.px(3, 105, c_red_d)
        bg.px(93, 105, c_red_d)
        # ---- 檐角鞭炮串 ----
        bg.vline(86, 118, 32, c_gold_d)
        for i in range(6):
            yy = 121 + i * 5
            xx = 84 + ((i & 1) << 1)
            fill_rect(bg, xx, yy, 4, 4, c_red)
            bg.hline(xx, yy + 1, 4, c_gold)
            bg.px(xx + 1, yy + 3, c_red_d)
    def _house(self, bg):
        c_red = self.c_red
        c_red_m = self.c_red_m
        c_red_d = self.c_red_d
        c_gold = self.c_gold
        c_gold_d = self.c_gold_d
        # ---- 屋身（直通画面底边，不留地面）----
        fill_rect(bg, 172, 158, 67, 82, self.c_wall)
        for yy in (176, 188, 198, 214, 228):
            bg.hline(173, yy, 65, self.c_wall_d)
        bg.vline(172, 158, 81, self.c_wood)
        bg.vline(238, 158, 81, self.c_wood)
        bg.hline(172, 157, 67, c_gold_d)
        # 檐下阴影带
        fill_rect(bg, 176, 151, 62, 6, self.c_wall_d)
        # ---- 屋顶瓦面 ----
        for yy in range(130, 151):
            tt = (yy - 130) * 0.05
            xl = int(190 - 36 * tt)
            xr = int(220 + 20 * tt)
            bg.hline(xl, yy, xr - xl + 1, self.c_tile)
        # 瓦楞
        for xx in range(160, 240, 7):
            d = xx - 205
            if d < 0:
                d = -d
            y0 = 130 + (d - 15) * 0.70
            if y0 < 130.0:
                y0 = 130.0
            y0 = int(y0) + 1
            if y0 < 150:
                bg.vline(xx, y0, 150 - y0, self.c_tile_hi)
        # 屋脊 + 吻兽
        bg.hline(190, 130, 31, c_gold)
        bg.vline(189, 125, 5, c_gold)
        bg.vline(221, 125, 5, c_gold)
        bg.px(189, 124, c_red)
        bg.px(221, 124, c_red)
        # 檐口（两端翘）
        bg.line(152, 143, 161, 150, c_gold)
        bg.hline(161, 150, 79, c_gold)
        bg.line(226, 150, 239, 143, c_gold)
        bg.hline(162, 151, 76, c_red_d)
        bg.px(152, 142, c_red)
        bg.px(239, 142, c_red)
        # ---- 两扇暖窗 ----
        for (wx, wy, ww, wh) in self.wins:
            fill_rect(bg, wx, wy, ww, wh, self.c_win_dim)
            bg.hline(wx, wy, ww, c_gold)
            bg.hline(wx, wy + wh - 1, ww, c_gold)
            bg.vline(wx, wy, wh, c_gold)
            bg.vline(wx + ww - 1, wy, wh, c_gold)
            bg.vline(wx + ww // 2, wy + 1, wh - 2, c_gold_d)
            bg.hline(wx + 1, wy + wh // 2, ww - 2, c_gold_d)
            bg.hline(wx - 1, wy + wh, ww + 2, self.c_wood)
        # ---- 拱门 ----
        for dy in range(-9, 1):
            q = 81 - dy * dy
            if q < 0:
                continue
            hw = int(10 * math.sqrt(q) / 9.0)
            bg.hline(203 - hw, 190 + dy, hw * 2 + 1, self.c_wood)
        fill_rect(bg, 193, 190, 21, 50, self.c_wood)
        for dy in range(-10, 1):
            q = 100 - dy * dy
            if q < 0:
                continue
            hw = int(11 * math.sqrt(q) / 10.0)
            bg.px(203 - hw, 190 + dy, c_gold_d)
            bg.px(203 + hw, 190 + dy, c_gold_d)
        bg.vline(203, 184, 56, self.c_wood_hi)
        bg.vline(192, 190, 50, c_gold_d)
        bg.vline(214, 190, 50, c_gold_d)
        bg.px(200, 197, c_gold)
        bg.px(206, 197, c_gold)

    # ---------------- 烟花生成 ----------------
    def _launch(self, kind=None):
        # v2.4.0：v4 背景内容最高点 y84（灯笼顶）、狮头顶 y≈109，
        # 爆点上限放宽到 y≤70（仍在狮头顶之上 39px、灯笼顶之上），x 拉满全宽
        # （左右两个发射点分摊）
        if random.random() < 0.42:
            x = random.randint(140, 212)
            y = 148.0
        else:
            x = random.randint(30, 128)
            y = 234.0
        ty = float(random.randint(28, 70))
        if kind is None:
            kind = self.next_kind
            self.next_kind = (self.next_kind + 1) % 9
        ci = random.randrange(8)
        if kind == 2:
            ci = 1 if (ci & 1) else 2
        elif kind == 4:
            ci = 3 if (ci & 1) else 0
        elif kind == 5:
            ci = 1 if (ci & 1) else 0
        elif kind == 7:
            ci = 7
        self.rockets.append([float(x), y, -3.25, ty, kind, ci])

    def _part(self, x, y, vx, vy, g, life, ci, tw, grp=0):
        # [x,y,尾巴x,尾巴y,vx,vy,g,life,lvl,ci,tw,grp,(降档阈值)]
        self.parts.append([x, y, x, y, vx, vy, g, life, 0, ci, tw, grp,
                           (life * 0.66, life * 0.42, life * 0.21)])

    def _spawn_burst(self, x, y, kind, ci, sc=1.0):
        parts = self.parts
        n_scale = self.pscale * sc
        if n_scale < 0.35:
            n_scale = 0.35
        if kind == 0:                       # 菊花：均匀向四周放射
            n = int(17 * n_scale)
            if n < 8:
                n = 8
            for i in range(n):
                a = TWO_PI * i / n + random.uniform(-0.07, 0.07)
                v = random.uniform(3.3, 4.1) * sc
                self._part(x, y, math.cos(a) * v, math.sin(a) * v,
                           0.032, random.uniform(58, 74), ci, 0)
            c2 = 7 if ci != 7 else 1
            for i in range(5):               # 亮芯
                a = 1.0472 * i + 0.3
                self._part(x, y, math.cos(a) * 1.6, math.sin(a) * 1.6,
                           0.032, 40, c2, 0)
        elif kind == 1:                     # 双色环：外环 + 内环异色
            c2 = (ci + 3) % 8
            n = int(14 * n_scale)
            if n < 8:
                n = 8
            for i in range(n):
                a = TWO_PI * i / n
                self._part(x, y, math.cos(a) * 4.6 * sc, math.sin(a) * 4.6 * sc,
                           0.024, 68, ci, 0)
            n = int(9 * n_scale)
            if n < 5:
                n = 5
            for i in range(n):
                a = TWO_PI * i / n + 0.26
                self._part(x, y, math.cos(a) * 2.4 * sc, math.sin(a) * 2.4 * sc,
                           0.024, 62, c2, 0)
        elif kind == 2:                     # 垂柳：慢外扩 + 大重力下垂
            n = int(17 * n_scale)
            if n < 8:
                n = 8
            for i in range(n):
                a = TWO_PI * i / n + random.uniform(-0.08, 0.08)
                v = random.uniform(2.5, 3.2) * sc
                self._part(x, y, math.cos(a) * v, math.sin(a) * v - 0.9,
                           0.150, random.uniform(74, 90), ci, 0)
        elif kind == 3:                     # 土星环：扁环 + 中心球
            c2 = (ci + 4) % 8
            n = int(15 * n_scale)
            if n < 8:
                n = 8
            for i in range(n):
                a = TWO_PI * i / n
                self._part(x, y, math.cos(a) * 4.8 * sc,
                           math.sin(a) * 4.8 * 0.36 * sc - 0.2, 0.030, 66, ci, 0)
            n = int(8 * n_scale)
            if n < 5:
                n = 5
            for i in range(n):
                a = TWO_PI * i / n + 0.36
                self._part(x, y, math.cos(a) * 2.0 * sc, math.sin(a) * 2.0 * sc,
                           0.032, 60, c2, 0)
        elif kind == 4:                     # 心形（连成轮廓）
            if ci != 3 and ci != 0:
                ci = 3 if (ci & 1) else 0
            n = 20
            for i in range(n + 1):
                th = TWO_PI * (i % n) / n
                s = math.sin(th)
                vx = s * s * s * 16.0 * 0.225 * sc
                vy = -(13.0 * math.cos(th) - 5.0 * math.cos(2.0 * th)
                       - 2.0 * math.cos(3.0 * th) - math.cos(4.0 * th)) * 0.20 * sc
                self._part(x, y, vx, vy, 0.022, 62, ci, 0, 1)
        elif kind == 5:                     # 五角星（之字形连成星形轮廓）
            for i in range(5):
                a = -1.5708 + TWO_PI * i / 5.0
                self._part(x, y, math.cos(a) * 3.9 * sc, math.sin(a) * 3.9 * sc,
                           0.026, 68, ci, 1, 1)
                a2 = a + 0.6283
                self._part(x, y, math.cos(a2) * 1.6 * sc, math.sin(a2) * 1.6 * sc,
                           0.026, 64, ci, 0, 1)
            a = -1.5708
            self._part(x, y, math.cos(a) * 3.9 * sc, math.sin(a) * 3.9 * sc,
                       0.026, 68, ci, 1, 1)
            c2 = (ci + 4) % 8
            for i in range(5):
                a = 1.2566 * i + 0.39
                self._part(x, y, math.cos(a) * 2.7 * sc, math.sin(a) * 2.7 * sc,
                           0.026, 60, c2, 0)
        elif kind == 6:                     # 风车螺旋：两条旋臂连成螺旋线
            c2 = (ci + 4) % 8
            for arm in (0, 1):
                for j in range(1, 10):
                    a = arm * 3.14159 + j * 0.40
                    v = (0.75 + j * 0.27) * sc
                    self._part(x, y, math.cos(a) * v, math.sin(a) * v,
                               0.022, 66, ci, 0, arm + 1)
            for i in range(3):
                a = 2.0944 * i + 0.4
                self._part(x, y, math.cos(a) * 0.85, math.sin(a) * 0.85,
                           0.020, 40, c2, 0)
        elif kind == 7:                     # 银冠闪烁：明灭交替
            n = int(18 * n_scale)
            if n < 8:
                n = 8
            for i in range(n):
                a = TWO_PI * i / n + random.uniform(-0.12, 0.12)
                v = random.uniform(2.4, 3.6) * sc
                self._part(x, y, math.cos(a) * v, math.sin(a) * v,
                           0.032, random.uniform(62, 78), 7, 1)
        else:                               # 二次爆裂：小壳 + 延迟散出 3 团
            n = int(8 * n_scale)
            if n < 6:
                n = 6
            for i in range(n):
                a = TWO_PI * i / n
                self._part(x, y, math.cos(a) * 2.8 * sc, math.sin(a) * 2.8 * sc,
                           0.020, 34, ci, 0)
            ks = (0, 1, 7)
            for i in range(3):
                ang = 2.0944 * i + 0.5
                dx = math.cos(ang) * 13.0 * sc
                dy = math.sin(ang) * 10.0 * sc
                self.pending.append([16.0 + i * 5.0, x + dx, y + dy,
                                     ks[i], (ci + 2 + i) % 8, 0.62 * sc])
        self.flashes.append([x, y, 8.0, ci])
        if len(parts) > 220:
            del parts[:len(parts) - 220]

    # ---------------- 逻辑 ----------------
    def update(self, dt):
        k = dt / 40.0
        if k <= 0:
            k = 1.0
        elif k > 3:
            k = 3.0
        self.t += k
        t = self.t
        # 「托举站立」剩余帧数（舞狮被撑起定格，两条绘制路径共用）
        if getattr(self, "lift_t", 0) > 0:
            self.lift_t -= k
            if self.lift_t < 0:
                self.lift_t = 0

        # ---- 烟花：自动轮换种类发射 ----
        self.launch_t -= k
        if self.launch_t <= 0:
            if len(self.parts) < 190:
                self._launch()
                span = 22 - self.density * 3
                if span < 10:
                    span = 10
                self.launch_t = span + random.uniform(0, 6)
            else:
                self.launch_t = 6.0

        # 火箭上升
        rocks = self.rockets
        i = 0
        while i < len(rocks):
            r = rocks[i]
            r[1] += r[2] * k
            if r[1] <= r[3]:
                rocks.pop(i)
                self._spawn_burst(r[0], r[3], r[4], r[5], 1.0)
            else:
                i += 1

        # 延迟的二段爆
        pend = self.pending
        i = 0
        while i < len(pend):
            p = pend[i]
            p[0] -= k
            if p[0] <= 0:
                pend.pop(i)
                self._spawn_burst(p[1], p[2], p[3], p[4], p[5])
            else:
                i += 1

        # 粒子（重力 + 阻力；尾巴点直接算好，draw 只做整数转换）
        parts = self.parts
        drag = 1.0 - 0.080 * k
        tfk = 3.4 * k
        tfk2 = 0.8 * k
        i = 0
        while i < len(parts):
            p = parts[i]
            vx = p[4] * drag
            vy = p[5] * drag + p[6] * k
            nx = p[0] + vx * k
            ny = p[1] + vy * k
            p[4] = vx
            p[5] = vy
            p[0] = nx
            p[1] = ny
            if p[10]:
                p[2] = nx - vx * tfk2
                p[3] = ny - vy * tfk2
            else:
                p[2] = nx - vx * tfk
                p[3] = ny - vy * tfk
            lf = p[7] - k
            p[7] = lf
            lv = p[8]
            if lv < 3 and lf <= p[12][lv]:
                p[8] = lv + 1
            if lf <= 0.0 or ny > 244.0:
                parts.pop(i)
            else:
                i += 1

        # 爆闪
        fls = self.flashes
        i = 0
        while i < len(fls):
            f = fls[i]
            f[2] -= k
            if f[2] <= 0:
                fls.pop(i)
            else:
                i += 1

        # ---- 舞狮：v2.3.0 贴片表演状态机（位图模式）----
        if self.bmp is not None:
            self._lion_tick(dt * 0.001)
            return

        # ---- 舞狮（v2.0.0 矢量画法，位图素材缺失时回退用）----
        spd = 0.55 + 0.40 * s64(t * 0.045 + 0.7)
        if spd < 0.18:
            spd = 0.18
        if self.hop_cd > 0:
            self.hop_cd -= k
        if self.lion_hop > 0:
            self.lion_hop -= k
            u = 1.0 - self.lion_hop / 26.0
            if u < 0.0:
                u = 0.0
            elif u > 1.0:
                u = 1.0
            arc = s64(u * 3.14159)
            self.lion_hop_y = -arc * 13.0
            self.lion_tuck = arc
            if self.lion_hop <= 0:
                self.lion_hop = 0.0
                self.lion_hop_y = 0.0
                self.lion_tuck = 0.0
        if self.lion_turn > 0:
            # 原地转身：前半段压扁到 0，后半段从 0 展开（方向在中点翻转）
            self.lion_turn -= k
            if self.lion_turn <= 7.0 and not self.lion_flip:
                self.lion_flip = True
                self.lion_dir = -self.lion_dir
                self.lion_ph += 1.2
            if self.lion_turn <= 0:
                self.lion_turn = 0.0
                self.lion_flip = False
            self.lion_ph += (0.14 + 0.10 * spd) * k
        else:
            self.lion_x += self.lion_dir * spd * k
            self.lion_ph += (0.30 * spd + 0.035) * k
            if self.lion_x > 150.0 and self.lion_dir > 0:
                self.lion_x = 150.0
                self.lion_turn = 14.0
                self.lion_flip = False
            elif self.lion_x < 100.0 and self.lion_dir < 0:
                self.lion_x = 100.0
                self.lion_turn = 14.0
                self.lion_flip = False
            elif self.lion_hop <= 0 and self.hop_cd <= 0 and s64(t * 0.06 + 2.1) > 0.975:
                self.lion_hop = 26.0
                self.hop_cd = 80.0
        # 眨眼
        if self.lion_blink > 0:
            self.lion_blink -= k
        else:
            self.blink_wait -= k
            if self.blink_wait <= 0:
                self.lion_blink = 4.5
                self.blink_wait = 80.0 + random.uniform(0, 90)

        # ---- 小朋友：跟着狮子跑 ----
        target = self.lion_x + self.lion_dir * 66.0
        if target < 20.0:
            target = 20.0
        elif target > 222.0:
            target = 222.0
        d = target - self.child_x
        ad = d if d >= 0 else -d
        if ad < 40.0:
            cap = 1.5          # 正常跟走
        elif ad < 80.0:
            cap = 2.6          # 小跑
        else:
            cap = 3.8          # 为了绕到另一侧，冲刺（缩短从狮被后面钻过去的时间）
        step = d * 0.065
        if step > cap:
            step = cap
        elif step < -cap:
            step = -cap
        self.child_x += step * k
        if d > 0.6 and self.child_dir < 0:
            self.child_dir = 1
            if self.child_hop <= 0:
                self.child_hop = 12.0
        elif d < -0.6 and self.child_dir > 0:
            self.child_dir = -1
            if self.child_hop <= 0:
                self.child_hop = 12.0
        sp = step if step >= 0 else -step
        if sp < 0.06:
            self.child_ph += 0.04 * k
        else:
            self.child_ph += (0.14 + sp * 0.26) * k
        if self.child_hop > 0:
            self.child_hop -= k
            u = 1.0 - self.child_hop / 12.0
            if u < 0.0:
                u = 0.0
            elif u > 1.0:
                u = 1.0
            self.child_hop_y = -s64(u * 3.14159) * 5.0
            if self.child_hop <= 0:
                self.child_hop = 0.0
                self.child_hop_y = 0.0
        # 眨眼
        if self.c_blink > 0:
            self.c_blink -= k
        else:
            self.c_wait -= k
            if self.c_wait <= 0:
                self.c_blink = 4.5
                self.c_wait = 100.0 + random.uniform(0, 120)

    # ---------------- 舞狮贴片表演（v2.3.0） ----------------
    def _lion_tick(self, ds):
        """贴片舞狮状态机：走入 → 表演（作揖×2+踏步）→ 走出 → 再进场。
        帧切换时机用固定时刻表 + 走路颠步正弦衔接，避免硬切跳变的生硬感。"""
        self.lt += ds
        if self.lhop > 0:
            self.lhop -= ds
            if self.lhop <= 0:
                self.lhop = 0.0
        lt = self.lt
        if self.lmode == "enter":
            self.lx -= LION_WALK_SPD * ds
            if self.lbow_req and self.lx > 40.0:
                # 走入途中点到「作揖」：就地停下开演
                self.lbow_req = False
                self.lmode = "act"
                self.lt = 0.0
            elif self.lx <= LION_ACT_X:
                self.lx = LION_ACT_X
                self.lmode = "act"
                self.lt = 0.0
            else:
                self.lfr = "lion_a" if (int(lt / 0.15) & 1) == 0 else "lion_b"
                self.lbob = -int(abs(s64(lt * 21.0)) * 2.0)   # 迈步颠步起伏
                return
        elif self.lmode == "act":
            # 按时刻表推进；随时响应新的作揖请求（重新演一遍）
            if self.lbow_req:
                self.lbow_req = False
                self.lt = 0.0
                lt = 0.0
            acc = 0.0
            seg = "a"
            for dur, k in LION_ACT_SCHED:
                if lt < acc + dur:
                    seg = k
                    break
                acc += dur
            else:
                self.lmode = "exit"
                self.lt = 0.0
                self.lbob = 0
                return
            if seg == "tap":
                self.lfr = "lion_a" if (int(lt / 0.13) & 1) == 0 else "lion_b"
                self.lbob = -int(abs(s64(lt * 26.0)) * 1.5)   # 踏步小幅颠动
            elif seg == "c":
                self.lfr = "lion_c"
                self.lbob = int(s64(lt * 4.5) * 1.0)          # 作揖时身体轻轻下沉呼吸
            else:
                self.lfr = "lion_a"
                self.lbob = int(s64(lt * 1.4) * 1.0)          # 站立慢呼吸
            return
        else:  # exit：朝右走出（镜像帧），走完再从右侧正向进场（素材朝左）
            self.lx += LION_WALK_SPD * ds
            if self.lx >= LION_GONE_X:
                self.lx = LION_HOME_X
                self.lmode = "enter"
                self.lt = 0.0
                self.lfr = "lion_a"
                self.lbob = 0
                return
            self.lfr = "lion_a_r" if (int(lt / 0.15) & 1) == 0 else "lion_b_r"
            self.lbob = -int(abs(s64(lt * 21.0)) * 2.0)

    def _lion_sprite(self, cv):
        """贴片舞狮：脚底对齐基线，走路颠步 / 跃起弧线都落在 y 上"""
        w, h, buf = self.lspr[self.lfr]
        hy = LION_FEET_Y - h + self.lbob
        if getattr(self, "lift_t", 0) > 0:
            # 托举站立：0~60 帧一个"撑起→定格→放下"的平滑弧线（最高抬 20px）
            u = 1.0 - self.lift_t / 60.0
            lift = s64(min(1.0, u * 3.0) * 3.14159 * 0.5)
            if u > 0.7:
                lift = s64(max(0.0, (1.0 - u) / 0.3) * 3.14159 * 0.5)
            hy -= int(lift * 32.0)
        if self.lhop > 0:
            u = 1.0 - self.lhop / LION_HOP_T
            hy -= int(s64(u * 3.14159) * 14.0)
        cv.blit_key(int(self.lx) - w // 2, hy, buf, w, h)

    # ---------------- 绘制 ----------------
    def _draw_v23(self, cv):
        """v2.3.0 位图分支：bg.bin 整帧还原 → 代码烟花（天上）→ 舞狮贴片（最上层）"""
        cv.buf[:] = self.bmp
        t = self.t
        # 火箭（从建筑后面升起，画在狮子之下被天然遮挡）
        for r in self.rockets:
            rx = int(r[0])
            ry = int(r[1])
            pal = self.pal[r[5]]
            if self.trail:
                cv.line(rx, ry + 2, rx, ry + 9, pal[2])
                cv.px(rx, ry + 2, pal[1])
                cv.px(rx, ry + 4, pal[1])
            cv.glow(rx, ry, self.c_core, pal[1])
        # 爆闪
        for f in self.flashes:
            fx = int(f[0])
            fy = int(f[1])
            pal = self.pal[f[3]]
            cv.line(fx - 4, fy, fx + 4, fy, pal[0])
            cv.line(fx, fy - 4, fx, fy + 4, pal[0])
            cv.line(fx - 3, fy - 3, fx + 3, fy + 3, pal[1])
            cv.line(fx - 3, fy + 3, fx + 3, fy - 3, pal[1])
            cv.glow(fx, fy, self.c_core, pal[0])
        # 烟花粒子（爆点上限 y≤70，狮头顶 y≈109 之上；垂落的火星被狮子贴片遮住）
        lastg = 0
        lpx = 0
        lpy = 0
        t55 = t * 0.55
        for p in self.parts:
            pal = self.pal[p[9]]
            lv = p[8]
            c = pal[lv]
            if p[10]:
                if s64(t55 + p[0] * 0.37) < 0.0:
                    c = pal[2] if lv < 2 else pal[3]
            ix = int(p[0])
            iy = int(p[1])
            cv.line(int(p[2]), int(p[3]), ix, iy, c)
            gp = p[11]
            if gp and gp == lastg:
                cv.line(lpx, lpy, ix, iy, c)
            lastg = gp
            lpx = ix
            lpy = iy
        # 舞狮贴片 + 提灯笼小朋友（位图路径也要画小朋友，否则托举动作看不到托举者）
        cdx = abs(self.child_x - self.lion_x)
        if cdx < 34.0 and getattr(self, 'lift_t', 0) <= 0:
            self._draw_child(cv)   # 平常近身：小朋友在狮身后
            self._lion_sprite(cv)
        else:
            self._lion_sprite(cv)
            self._draw_child(cv)   # 托举时小朋友在上层，露出举臂姿态

    def draw(self, cv):
        if self.bmp is not None and self.lspr:
            self._draw_v23(cv)
            return
        cv.buf[:] = self.bg
        t = self.t
        # 会闪的星
        for s in self.stars1:
            b = s64(t * 0.07 + s[2])
            if b > 0.55:
                cv.px(s[0], s[1], self.c_white)
                cv.px(s[0] + 1, s[1], self.c_star_d)
                cv.px(s[0], s[1] + 1, self.c_star_d)
            elif b > -0.2:
                cv.px(s[0], s[1], self.c_star_d)
        # 场景灯笼：绕挂点低频轻摆（整只灯 + 流苏）
        lans = self.lanterns
        for i in range(len(lans)):
            self._lantern_live(cv, lans[i], t)

        # 窗内烛火闪
        for i in range(len(self.wins)):
            wx = self.wins[i][0]
            wy = self.wins[i][1]
            ww = self.wins[i][2]
            wh = self.wins[i][3]
            f = s64(t * 0.11 + i * 1.9)
            if f > 0.15:
                c = self.c_amber_hi
            elif f > -0.45:
                c = self.c_amber
            else:
                c = self.c_win_dim
            fx = wx + (ww >> 1) - 4
            fy = wy + (wh >> 1) + 2
            cv.px(fx, fy, c)
            cv.px(fx + 1, fy, c)
            cv.px(fx, fy + 1, self.c_amber)
            cv.px(fx + 1, fy + 1, self.c_amber)

        # 火箭
        for r in self.rockets:
            rx = int(r[0])
            ry = int(r[1])
            pal = self.pal[r[5]]
            if self.trail:
                cv.line(rx, ry + 2, rx, ry + 9, pal[2])
                cv.px(rx, ry + 2, pal[1])
                cv.px(rx, ry + 4, pal[1])
            cv.glow(rx, ry, self.c_core, pal[1])

        # 爆闪
        for f in self.flashes:
            fx = int(f[0])
            fy = int(f[1])
            pal = self.pal[f[3]]
            cv.line(fx - 4, fy, fx + 4, fy, pal[0])
            cv.line(fx, fy - 4, fx, fy + 4, pal[0])
            cv.line(fx - 3, fy - 3, fx + 3, fy + 3, pal[1])
            cv.line(fx - 3, fy + 3, fx + 3, fy - 3, pal[1])
            cv.glow(fx, fy, self.c_core, pal[0])

        # 烟花粒子（沿速度方向拉出彗尾；同组粒子依次连线成花型）
        lastg = 0
        lpx = 0
        lpy = 0
        t55 = t * 0.55
        for p in self.parts:
            pal = self.pal[p[9]]
            lv = p[8]
            c = pal[lv]
            if p[10]:
                if s64(t55 + p[0] * 0.37) < 0.0:
                    c = pal[2] if lv < 2 else pal[3]
            ix = int(p[0])
            iy = int(p[1])
            cv.line(int(p[2]), int(p[3]), ix, iy, c)
            gp = p[11]
            if gp and gp == lastg:
                cv.line(lpx, lpy, ix, iy, c)
            lastg = gp
            lpx = ix
            lpy = iy

        # 地面角色（在烟花之前层，画在最上面）
        # 小朋友要绕到狮子另一侧时会"穿过"狮身 —— 近身时改成先画，看起来是从狮被后面钻过去
        cdx = self.child_x - self.lion_x
        if cdx < 0:
            cdx = -cdx
        if cdx < 34.0:
            self._draw_child(cv)
            self._draw_lion(cv)
        else:
            self._draw_lion(cv)
            self._draw_child(cv)

    # ---------------- 造型精灵（setup 预渲染一次，每帧透明贴图） ----------------
    def _build_sprites(self):
        from core.canvas import Canvas
        # 小绒球/圆点精灵（r 大→小 三层同心圆，size = 2*r1+1）
        self.pom_ruff = self._mk_pom(6, self.c_gold_d, 4, self.c_amber_hi, 1, self.c_gold)
        self.pom_knee = self._mk_pom(3, self.c_gold_d, 2, self.c_amber_hi, 0, 0)
        self.pom_ank = self._mk_pom(3, self.c_gold_d, 2, self.c_white, 0, 0)
        self.pom_ankf = self._mk_pom(2, self.c_amber_d, 1, self.c_amber_hi, 0, 0)
        self.pom_tail = self._mk_pom(5, self.c_gold_d, 3, self.c_amber_hi, 1, self.c_gold)
        self.pom_tail2 = self._mk_pom(5, self.c_gold_d, 3, self.c_amber_hi, 2, self.c_amber)
        self.pom_root = self._mk_pom(3, self.c_red_d, 2, self.c_red_m, 0, 0)
        self.pom_hand = self._mk_pom(2, self.c_gold_d, 1, self.c_face, 0, 0)
        self.pom_hem = self._mk_pom(2, self.c_gold_d, 1, self.c_white, 0, 0)
        self.pom_hem2 = self._mk_pom(2, self.c_gold_d, 1, self.c_amber_hi, 0, 0)
        # 灯笼灯身（大/小两种尺寸）：灯身+竖筋+高光+顶盖+底盖
        self.lan_big = self._mk_lantern(6, 7)
        self.lan_sml = self._mk_lantern(5, 6)
        ro = self._paint_lion_head(False)
        rb = self._paint_lion_head(True)
        # 狮头精灵集：(朝向档位 f=全宽/h=半宽/q=四分之一宽, 眨眼, 朝右=1/朝左=0) → (buf, w, 锚 x)
        ls = {}
        for lv, w2 in (("f", L_SPR_W), ("h", 27), ("q", 14)):
            for bl, src in ((0, ro), (1, rb)):
                if lv == "f":
                    b = src
                    ax2 = L_SPR_AX
                else:
                    b, ax2 = _squish_buf(src, L_SPR_W, L_SPR_H, L_SPR_AX, w2)
                ls[(lv, bl, 1)] = (b, w2, ax2)
                ls[(lv, bl, 0)] = (_flip_buf(b, w2, L_SPR_H), w2, w2 - 1 - ax2)
        self.lspr = ls
        cb = self._paint_child_body()
        self.cspr_body_r = cb
        self.cspr_body_l = _flip_buf(cb, C_BODY_W, C_BODY_H)
        ch = self._paint_child_head(False)
        chb = self._paint_child_head(True)
        self.cspr_head_r = ch
        self.cspr_head_rb = chb
        self.cspr_head_l = _flip_buf(ch, C_HEAD_W, C_HEAD_H)
        self.cspr_head_lb = _flip_buf(chb, C_HEAD_W, C_HEAD_H)

    def _mk_pom(self, r1, c1, r2, c2, r3, c3):
        from core.canvas import Canvas
        n = r1 * 2 + 1
        cv = Canvas(n, n)
        fdisc(cv, r1, r1, r1, c1)
        if r2 > 0:
            fdisc(cv, r1, r1, r2, c2)
        if r3 > 0:
            fdisc(cv, r1, r1, r3, c3)
        return cv.buf

    def _mk_lantern(self, rx, ry):
        from core.canvas import Canvas
        w = rx * 2 + 3
        h = ry * 2 + 3
        cv = Canvas(w, h)
        cx = w >> 1
        cy = h >> 1
        c_red = self.c_red
        cv.line(cx - rx // 2 - 1, cy - ry - 1, cx - rx // 2 - 1 + (rx + 2) - 1, cy - ry - 1, self.c_gold)
        fell(cv, cx, cy, rx, ry, c_red)
        cv.line(cx - rx // 2, cy - ry + 2, cx - rx // 2, cy - ry + 2 + (ry * 2 - 3) - 1, self.c_red_d)
        cv.line(cx + rx // 2, cy - ry + 2, cx + rx // 2, cy - ry + 2 + (ry * 2 - 3) - 1, self.c_red_d)
        cv.line(cx - rx + 2, cy - 2, cx - rx + 2, cy - 2 + 4 - 1, self.c_red_m)
        cv.line(cx - rx // 2 - 1, cy + ry, cx - rx // 2 - 1 + (rx + 2) - 1, cy + ry, self.c_gold)
        return (cv.buf, w, h, cx, cy)

    def _paint_lion_head(self, blink):
        """南狮头 v3（按侧面简笔参考重画）：整块锯齿鬃毛 + 愤怒眉眼 + 宽口獠牙 + 头顶双触须"""
        import math
        from core.canvas import Canvas
        cv = Canvas(L_SPR_W, L_SPR_H)
        c_red = self.c_red
        c_red_m = self.c_red_m
        c_red_d = self.c_red_d
        c_gold = self.c_gold
        c_gold_d = self.c_gold_d
        c_amber = self.c_amber
        c_amber_hi = self.c_amber_hi
        c_amber_d = self.c_amber_d
        c_white = self.c_white
        c_coal = self.c_coal
        cx = L_SPR_AX
        cy = L_SPR_AY
        # ---- 整块锯齿鬃毛：两层琥珀色绒团叠出毛边（不再是散开的独立绒球）----
        for i in range(14):
            a = math.pi * 2 * i / 14
            x = int(cx + math.cos(a) * 17)
            y = int(cy + math.sin(a) * 16)
            fdisc(cv, x, y, 3, c_amber_d)
        for i in range(14):
            a = math.pi * 2 * (i + 0.5) / 14
            x = int(cx + math.cos(a) * 13)
            y = int(cy + math.sin(a) * 12)
            fdisc(cv, x, y, 5, c_amber_d)
            fdisc(cv, x, y, 4, c_amber)
        for i in range(10):
            a = math.pi * 2 * i / 10
            x = int(cx + math.cos(a) * 9)
            y = int(cy + math.sin(a) * 8)
            fdisc(cv, x, y, 4, c_amber)
        # ---- 脸盘（金）----
        fell(cv, cx, cy, 12, 11, c_gold_d)
        fell(cv, cx, cy, 11, 10, c_gold)
        # ---- 愤怒眉（粗红，内低外高）----
        cv.line(cx - 9, cy - 8, cx - 3, cy - 6, c_red_m)
        cv.line(cx - 9, cy - 7, cx - 3, cy - 5, c_red_m)
        cv.line(cx + 3, cy - 6, cx + 9, cy - 8, c_red_m)
        cv.line(cx + 3, cy - 5, cx + 9, cy - 7, c_red_m)
        # ---- 大眼（白底黑瞳）----
        for ex in (cx - 5, cx + 5):
            fdisc(cv, ex, cy - 3, 3, c_white)
            fdisc(cv, ex, cy - 3, 2, c_coal)
            cv.px(ex - 1, cy - 4, c_white)
        # ---- 鼻 ----
        fdisc(cv, cx, cy, 2, c_amber_hi)
        # ---- 宽口：暗红口腔 + 上獠牙 + 下排牙 + 金唇 ----
        for dy in range(0, 9):
            hw = 8 - dy // 3
            if hw < 4:
                hw = 4
            c = c_coal if dy > 1 else c_red_d
            cv.line(cx - hw, cy + 2 + dy, cx + hw, cy + 2 + dy, c)
        # 上獠牙两颗（白三角）
        for fangx in (cx - 5, cx + 5):
            cv.line(fangx - 1, cy + 3, fangx + 1, cy + 3, c_white)
            cv.line(fangx - 1, cy + 4, fangx, cy + 5, c_white)
            cv.px(fangx, cy + 6, c_white)
        # 下排小牙
        for tx in (cx - 6, cx - 2, cx + 2, cx + 6):
            cv.line(tx, cy + 10, tx, cy + 11, c_white)
        # 金唇下缘
        cv.line(cx - 8, cy + 12, cx + 8, cy + 12, c_gold)
        # 下巴白毛（5 颗小绒球连成边）
        for k in range(5):
            fdisc(cv, cx - 8 + k * 4, cy + 14, 2, c_white)
        # ---- 头顶双触须（金杆 + 红球）----
        for sgn in (-1, 1):
            cv.line(cx + sgn * 4, cy - 12, cx + sgn * 7, cy - 18, c_gold)
            cv.line(cx + sgn * 4, cy - 11, cx + sgn * 7, cy - 17, c_gold_d)
            fdisc(cv, cx + sgn * 7, cy - 19, 2, c_red)
            cv.px(cx + sgn * 7, cy - 20, c_amber_hi)
        return cv.buf

    def _paint_child_body(self):
        from core.canvas import Canvas
        cv = Canvas(C_BODY_W, C_BODY_H)
        c_red = self.c_red
        c_gold = self.c_gold
        c_gold_d = self.c_gold_d
        ax = C_BODY_AX
        ay = C_BODY_AY
        for dy in range(-27, -10):
            if dy <= -25:
                w = 5
            elif dy <= -14:
                w = 6
            else:
                w = 7
            cv.line(ax - w, ay + dy, ax + w, ay + dy, c_red)
        cv.line(ax - 7, ay - 11, ax + 7, ay - 11, c_gold)
        cv.line(ax - 6, ay - 12, ax + 6, ay - 12, c_gold_d)
        cv.line(ax + 1, ay - 26, ax + 1, ay - 13, c_gold)
        for by_ in (-24, -20, -16):
            cv.px(ax + 2, ay + by_, c_gold)
        cv.line(ax - 4, ay - 27, ax + 1, ay - 23, c_gold)
        cv.line(ax + 5, ay - 27, ax + 1, ay - 23, c_gold)
        return cv.buf

    def _paint_child_head(self, blink):
        from core.canvas import Canvas
        cv = Canvas(C_HEAD_W, C_HEAD_H)
        c_red = self.c_red
        c_red_m = self.c_red_m
        c_red_d = self.c_red_d
        c_gold = self.c_gold
        c_gold_d = self.c_gold_d
        c_white = self.c_white
        c_face = self.c_face
        c_coal = self.c_coal
        cx = C_HEAD_AX
        cy = C_HEAD_AY
        # 脸
        fell(cv, cx, cy, 7, 7, c_gold_d)
        fell(cv, cx, cy, 6, 6, c_face)
        # 眼睛
        if blink:
            cv.line(cx - 4, cy, cx - 2, cy, c_coal)
            cv.line(cx + 2, cy, cx + 4, cy, c_coal)
        else:
            cv.line(cx - 4, cy, cx - 3, cy, c_coal)
            cv.line(cx - 4, cy + 1, cx - 3, cy + 1, c_coal)
            cv.line(cx + 3, cy, cx + 4, cy, c_coal)
            cv.line(cx + 3, cy + 1, cx + 4, cy + 1, c_coal)
            cv.px(cx - 4, cy, c_white)
            cv.px(cx + 3, cy, c_white)
        cv.px(cx - 5, cy + 2, self.c_pink)
        cv.px(cx + 4, cy + 2, self.c_pink)
        cv.line(cx - 1, cy + 4, cx + 1, cy + 4, c_red)
        cv.px(cx - 2, cy + 3, c_red)
        cv.px(cx + 2, cy + 3, c_red)
        # 虎头帽
        for edx in (-6, 6):
            ex_ = cx + edx
            ey_ = cy - 8
            fdisc(cv, ex_, ey_, 3, c_red_d)
            fdisc(cv, ex_, ey_, 2, c_gold)
            cv.px(ex_, ey_, c_red_m)
        fell(cv, cx, cy - 6, 8, 5, c_red_d)
        fell(cv, cx, cy - 6, 7, 4, c_gold)
        cv.line(cx - 2, cy - 10, cx + 2, cy - 10, c_red)
        cv.line(cx - 2, cy - 8, cx + 2, cy - 8, c_red)
        cv.line(cx, cy - 10, cx, cy - 8, c_red)
        cv.line(cx - 7, cy - 5, cx - 6, cy - 3, c_red_m)
        cv.line(cx + 7, cy - 5, cx + 6, cy - 3, c_red_m)
        for fdx in (-7, -4, -1, 2, 5):
            fdisc(cv, cx + fdx + 1, cy - 3, 2, c_gold_d)
            fdisc(cv, cx + fdx + 1, cy - 3, 1, c_white)
        fdisc(cv, cx, cy - 11, 3, c_red_d)
        fdisc(cv, cx, cy - 11, 2, c_red_m)
        cv.px(cx, cy - 11, c_gold)
        return cv.buf

    def _lantern_live(self, cv, l, t):
        px_ = l[0]
        py_ = l[1]
        cx = l[2]
        cy = l[3]
        rx = l[4]
        ry = l[5]
        dx = int(s64(t * 0.032 + l[6]) * l[7])
        c_red = self.c_red
        c_red_m = self.c_red_m
        c_red_d = self.c_red_d
        c_gold = self.c_gold
        c_gold_d = self.c_gold_d
        x = cx + dx
        # 挂绳
        cv.line(px_, py_, x, cy - ry - 1, self.c_gold_d)
        # 灯身（顶盖+灯身+竖筋+高光+底盖）整块贴图
        sp = self.lan_big if ry == 7 else self.lan_sml
        cv.blit_key(x - sp[3], cy - sp[4], sp[0], sp[1], sp[2])
        # 流苏（比灯身略滞后、摆幅更大）
        dx2 = dx + int(s64(t * 0.032 + l[6] + 0.45) * 1.4)
        cv.line(x, cy + ry + 1, x + dx2, cy + ry + 5, self.c_gold)
        cv.px(x + dx2, cy + ry + 5, self.c_amber)
        cv.px(x + dx2, cy + ry + 6, self.c_red)

    def _draw_lion(self, cv):
        c_red = self.c_red
        c_red_m = self.c_red_m
        c_red_d = self.c_red_d
        c_gold = self.c_gold
        c_gold_d = self.c_gold_d
        c_amber = self.c_amber
        c_amber_hi = self.c_amber_hi
        c_amber_d = self.c_amber_d
        c_white = self.c_white
        # 原地转身：横向定点压扁（xm=±32 为原宽）
        xm = 32 if self.lion_dir > 0 else -32
        if self.lion_turn > 0:
            tt = self.lion_turn
            if tt < 7.0:
                f = 1.0 - tt / 7.0
            else:
                f = (tt - 7.0) / 7.0
            if self.lion_dir < 0:
                f = -f
            xm = int(f * 32.0)
        ox = int(self.lion_x)
        g = self.lion_ph
        oy = int(236.0 + self.lion_hop_y + int(s64(g * 2.0 + 0.5) * 1.4))
        if getattr(self, "lift_t", 0) > 0:
            u = 1.0 - self.lift_t / 60.0
            lift = s64(min(1.0, u * 3.0) * 3.14159 * 0.5)
            if u > 0.7:
                lift = s64(max(0.0, (1.0 - u) / 0.3) * 3.14159 * 0.5)
            oy -= int(lift * 32.0)
        tuck = int(self.lion_tuck * 5.0)
        sgn = 1 if xm >= 0 else -1

        # ---- 1. 狮尾（粗绒尾 + 红飘带，在最后层）----
        tx0 = ox + ((-25 * xm) >> 5)
        ty0 = oy - 27
        w1 = int(s64(g * 2.0 - 5.0) * 2.4)
        w2 = int(s64(g * 2.0 - 5.7) * 3.0)
        w3 = int(s64(g * 2.0 - 6.4) * 2.4)
        m1x = ox + ((-31 * xm) >> 5)
        m1y = oy - 33 + w1
        e1x = ox + ((-35 * xm) >> 5)
        e1y = oy - 39 + w1
        cv.line(ox + ((-27 * xm) >> 5), oy - 25, ox + ((-35 * xm) >> 5), oy - 24 + w3, c_red_m)
        cv.line(ox + ((-35 * xm) >> 5), oy - 24 + w3, ox + ((-39 * xm) >> 5), oy - 21 + w3, c_red)
        cv.line(tx0, ty0, m1x, m1y, c_gold)
        cv.line(tx0, ty0 + 1, m1x, m1y + 1, c_gold)
        cv.line(m1x, m1y, e1x, e1y, c_gold)
        cv.line(m1x, m1y + 1, e1x, e1y + 1, c_gold)
        # 尾梢一簇大绒球
        for ti in range(3):
            if ti == 0:
                px_ = e1x
                py_ = e1y - 1
            elif ti == 1:
                px_ = ox + ((-39 * xm) >> 5)
                py_ = oy - 34 + w2
            else:
                px_ = ox + ((-36 * xm) >> 5)
                py_ = oy - 29 + w2
            if ti == 1:
                blit_c(cv, px_, py_, self.pom_tail2, 11)
            else:
                blit_c(cv, px_, py_, self.pom_tail, 11)
            cv.px(px_, py_, c_white)
        blit_c(cv, tx0, ty0, self.pom_root, 7)

        # ---- 2. 布身（波浪起伏的狮被）----
        xt = self._xt
        yt = self._yt
        yb = self._yb
        ym = self._ym
        for i in range(5):
            wv = s64(g * 2.0 - i * 0.9 - 0.4) * (1.0 + i * 0.55)
            xt[i] = ox + ((L_NX[i] * xm) >> 5)
            yt[i] = oy + int(L_NT[i] + wv)
            yb[i] = oy + int(L_NB[i] + wv * 0.75)
            ym[i] = yt[i] + ((yb[i] - yt[i]) >> 1)
        # 逐列填充（亮红布面 + 下摆暗红阴影）
        for i in range(4):
            x0 = xt[i]
            x1 = xt[i + 1]
            if x0 == x1:
                continue
            st = -1 if x1 < x0 else 1
            n = x1 - x0
            if n < 0:
                n = -n
            t0 = yt[i]
            t1 = yt[i + 1]
            b0 = yb[i]
            b1 = yb[i + 1]
            for j in range(n):
                xx = x0 + j * st
                a = t0 + ((t1 - t0) * j) // n
                b = b0 + ((b1 - b0) * j) // n
                d = b - a
                if d < 4:
                    continue
                q = d >> 2
                cv.line(xx, a + 2, xx, (a + 2) + (d - 2 - q) - 1, c_red)
                cv.line(xx, b - q, xx, (b - q) + (q) - 1, c_red_d)
        # 上沿亮边 / 下摆金边
        for i in range(4):
            cv.line(xt[i], yt[i] + 2, xt[i + 1], yt[i + 1] + 2, c_amber_hi)
            cv.line(xt[i], yb[i], xt[i + 1], yb[i + 1], c_gold)
        # 随布身起伏的一道金绣带 + 鳞点
        for i in range(4):
            d0 = yb[i] - yt[i]
            d1 = yb[i + 1] - yt[i + 1]
            cv.line(xt[i], yt[i] + ((d0 * 2) // 3), xt[i + 1], yt[i + 1] + ((d1 * 2) // 3), c_gold_d)
            cv.line(xt[i], yt[i] + (d0 // 3), xt[i + 1], yt[i + 1] + (d1 // 3), c_gold)
            cv.px(xt[i], yt[i] + (d0 // 3), c_amber_hi)
        # 下摆一圈绒球穗（密一点连成毛边）
        for i in range(4):
            x0 = xt[i]
            x1 = xt[i + 1]
            if x0 == x1:
                continue
            st = -1 if x1 < x0 else 1
            n = x1 - x0
            if n < 0:
                n = -n
            b0 = yb[i]
            b1 = yb[i + 1]
            j = 1
            while j < n:
                xx = x0 + j * st
                bb = b0 + ((b1 - b0) * j) // n
                if j & 4:
                    blit_c(cv, xx, bb + 1, self.pom_hem2, 5)
                else:
                    blit_c(cv, xx, bb + 1, self.pom_hem, 5)
                j += 4

        # ---- 3. 四条腿（对角步 + 抬蹄 + 收腿；前腿膝朝前、后腿飞节朝后）----
        for li in range(4):
            lg = L_LEGS[li]
            lx = lg[0]
            ph = lg[1]
            sw = int(s64(g + ph) * 4.0)
            lift = s64(g + ph + 1.1)
            if lift < 0.0:
                lift = 0.0
            hy_ = oy + lg[2]
            fy_ = oy - 2 - int(lift * 3.0) - tuck
            hx_ = ox + ((lx * xm) >> 5)
            kx_ = ox + (((lx + lg[3] * 4 + (sw >> 1)) * xm) >> 5)
            ky_ = (hy_ + fy_) >> 1
            fx_ = ox + (((lx + sw) * xm) >> 5)
            if lg[4]:
                c_leg = c_gold
                cv.line(hx_, hy_, kx_, ky_, c_leg)
                cv.line(hx_, hy_ + 1, kx_, ky_ + 1, c_leg)
                cv.line(hx_, hy_ + 2, kx_, ky_ + 2, c_amber_d)
                cv.line(kx_, ky_, fx_, fy_, c_leg)
                cv.line(kx_, ky_ + 1, fx_, fy_ + 1, c_leg)
                cv.line(kx_, ky_ + 2, fx_, fy_ + 2, c_amber_d)
                # 膝部绒球 / 踝部白毛（小精灵贴图）
                blit_c(cv, kx_, ky_, self.pom_knee, 7)
                blit_c(cv, fx_ - sgn, fy_ - 5, self.pom_ank, 7)
                # 蹄（金面红底）
                cv.line(fx_ - 3, fy_, (fx_ - 3) + (8) - 1, fy_, c_red_d)
                cv.line(fx_ - 3, fy_, (fx_ - 3) + (7) - 1, fy_, c_amber)
                cv.line(fx_ - 3, fy_ + 1, (fx_ - 3) + (7) - 1, fy_ + 1, c_red_m)
                cv.px(fx_ + 4, fy_, c_amber)
            else:
                cv.line(hx_, hy_, kx_, ky_, c_gold_d)
                cv.line(kx_, ky_, fx_, fy_, c_gold_d)
                cv.line(kx_, ky_ + 1, fx_, fy_ + 1, c_gold_d)
                blit_c(cv, fx_ - sgn, fy_ - 4, self.pom_ankf, 5)
                cv.line(fx_ - 3, fy_, (fx_ - 3) + (7) - 1, fy_, c_amber_d)
                cv.line(fx_ - 3, fy_ + 1, (fx_ - 3) + (7) - 1, fy_ + 1, c_red_d)

        # ---- 4. 脖圈白毛（连接布身与狮头的蓬松围脖）----
        for ri in range(4):
            rf = L_RUFF[ri]
            px_ = ox + ((rf[0] * xm) >> 5)
            py_ = oy + rf[1]
            blit_c(cv, px_, py_, self.pom_ruff, 13)
            cv.px(px_ - sgn, py_ - 1, c_white)

        # ---- 5. 狮头（鬃毛→耳→头壳→额饰→吻部→鼻→眼→眉→角 预渲染精灵，整块透明贴图）----
        hsx = int(s64(g * 2.0 + 1.0) * 1.8)
        hsink = int(s64(g * 2.0 + 2.0) * 1.4) - int(self.lion_tuck * 2.0)
        hx = ox + (((25 + hsx) * xm) >> 5)
        hy = oy - 42 + hsink
        am = xm if xm >= 0 else -xm
        lv = "f" if am >= 20 else ("h" if am >= 9 else "q")
        spr = self.lspr[(lv, 1 if self.lion_blink > 0 else 0, 1 if xm >= 0 else 0)]
        cv.blit_key(hx - spr[2], hy - L_SPR_AY, spr[0], spr[1], L_SPR_H)

    def _draw_child(self, cv):
        c_red = self.c_red
        c_red_m = self.c_red_m
        c_red_d = self.c_red_d
        c_gold = self.c_gold
        c_gold_d = self.c_gold_d
        c_amber = self.c_amber
        c_amber_hi = self.c_amber_hi
        c_amber_d = self.c_amber_d
        c_white = self.c_white
        c_face = self.c_face
        c_coal = self.c_coal
        xm = 32 if self.child_dir > 0 else -32
        sgn = 1 if xm >= 0 else -1
        ox = int(self.child_x)
        oy = int(238.0 + self.child_hop_y)
        lift_pose = 0.0
        if getattr(self, 'lift_t', 0) > 0:
            u = 1.0 - self.lift_t / 60.0
            lift_pose = min(1.0, u * 4.0) if u < 0.75 else max(0.0, (1.0 - u) / 0.25)
            oy += int(lift_pose * 3.0)   # 微蹲蓄力
        g = self.child_ph
        bob = int(s64(g * 2.0 + 0.3) * 1.0)
        oy2 = oy + bob
        tuckk = int(-self.child_hop_y * 0.9)

        # ---- 1. 后手臂（摆臂，先画在身后）----
        sw1 = int(s64(g) * 2.6)
        sw2 = int(s64(g + 0.4) * 3.8)
        shx = ox + ((-5 * xm) >> 5)
        shy = oy2 - 25
        if lift_pose > 0:
            # 托举姿态：后手臂高举过头，手伸向狮子（画面左侧）
            elx = ox + int((-4 * xm) >> 5)
            ely = oy2 - 21 - int(lift_pose * 9)
            hdx = ox + int((-11 * xm) >> 5)
            hdy = oy2 - 17 - int(lift_pose * 21)
        else:
            elx = ox + (((-9 + sw1) * xm) >> 5)
            ely = oy2 - 21
            hdx = ox + (((-10 + sw2) * xm) >> 5)
            hdy = oy2 - 17
        cv.line(shx, shy, elx, ely, c_red)
        cv.line(shx, shy + 1, elx, ely + 1, c_red)
        cv.line(elx, ely, hdx, hdy, c_red_d)
        cv.line(elx, ely + 1, hdx, hdy + 1, c_red_d)
        blit_c(cv, hdx, hdy, self.pom_hand, 5)

        # ---- 2. 两条腿（金裤 + 红鞋，交替迈步）----
        for li in range(2):
            lx = C_LEG_X[li]
            ph = C_LEG_PH[li]
            sw = int(s64(g + ph) * 3.2)
            lift = s64(g + ph + 1.1)
            if lift < 0.0:
                lift = 0.0
            hy_ = oy - 12
            fy_ = oy - 1 - int(lift * 2.4) - tuckk
            hx_ = ox + ((lx * xm) >> 5)
            kx_ = ox + (((lx + 2 + (sw >> 1)) * xm) >> 5)
            ky_ = (hy_ + fy_) >> 1
            fx_ = ox + (((lx + sw) * xm) >> 5)
            cv.line(hx_, hy_, kx_, ky_, c_amber)
            cv.line(hx_, hy_ + 1, kx_, ky_ + 1, c_amber)
            cv.line(kx_, ky_, fx_, fy_, c_amber)
            cv.line(kx_, ky_ + 1, fx_, fy_ + 1, c_amber)
            sx0 = fx_ - 2 if sgn > 0 else fx_ - 3
            cv.line(sx0, fy_, (sx0) + (6) - 1, fy_, c_red)
            cv.line(sx0, fy_ + 1, (sx0) + (6) - 1, fy_ + 1, c_red_m)

        # ---- 3. 唐装上身（亮红底 + 金滚边/盘扣，预渲染精灵整块贴图）----
        if xm >= 0:
            cv.blit_key(ox - C_BODY_AX, oy2 - C_BODY_AY, self.cspr_body_r, C_BODY_W, C_BODY_H)
        else:
            cv.blit_key(ox - (C_BODY_W - 1 - C_BODY_AX), oy2 - C_BODY_AY, self.cspr_body_l, C_BODY_W, C_BODY_H)

        # ---- 4. 金围巾（绕颈 + 身后飘带）----
        wv = int(s64(g * 2.0 + 0.6) * 2.4)
        cv.line(ox + ((-5 * xm) >> 5), oy2 - 28, ox + ((5 * xm) >> 5), oy2 - 28, c_gold)
        cv.line(ox + ((5 * xm) >> 5), oy2 - 28, ox + ((5 * xm) >> 5), oy2 - 26, c_gold)
        cv.line(ox + ((-5 * xm) >> 5), oy2 - 27, ox + ((-11 * xm) >> 5), oy2 - 25 + (wv >> 1), c_amber)
        cv.line(ox + ((-11 * xm) >> 5), oy2 - 25 + (wv >> 1), ox + ((-14 * xm) >> 5), oy2 - 21 + wv, c_amber_hi)

        # ---- 5. 头 + 虎头帽（预渲染精灵：大圆脸+五官+帽耳+王字+白毛帽檐+顶球）----
        hy = oy2 - 31 + int(s64(g * 2.0 + 1.2) * 0.9)
        if xm >= 0:
            spr = self.cspr_head_rb if self.c_blink > 0 else self.cspr_head_r
            sax = C_HEAD_AX
        else:
            spr = self.cspr_head_lb if self.c_blink > 0 else self.cspr_head_l
            sax = C_HEAD_W - 1 - C_HEAD_AX
        cv.blit_key(ox - sax, hy - C_HEAD_AY, spr, C_HEAD_W, C_HEAD_H)

        # ---- 7. 前手臂（举灯笼）----
        fshx = ox + ((4 * xm) >> 5)
        fshy = oy2 - 25
        felx = ox + ((8 * xm) >> 5)
        fely = oy2 - 22
        fhdx = ox + ((11 * xm) >> 5)
        fhdy = oy2 - 20
        cv.line(fshx, fshy, felx, fely, c_red)
        cv.line(fshx, fshy + 1, felx, fely + 1, c_red)
        cv.line(felx, fely, fhdx, fhdy, c_red)
        cv.line(felx, fely + 1, fhdx, fhdy + 1, c_red)
        cv.px(felx, fely, c_gold)
        cv.px(felx - sgn, fely + 1, c_gold)
        blit_c(cv, fhdx, fhdy, self.pom_hand, 5)

        # ---- 8. 小灯笼（低频钟摆 + 步幅轻晃）----
        swl = int(s64(g * 1.6 + 3.0) * 1.6) + int(s64(self.t * 0.040 + 1.7) * 2.0)
        lx_ = fhdx + swl
        ly_ = fhdy + 11
        top_y = fhdy + 4
        cv.line(fhdx, fhdy, fhdx + (swl >> 2), top_y, c_gold_d)
        cv.line(fhdx + (swl >> 2), top_y, lx_, ly_ - 6, c_gold_d)
        cv.line(lx_ - 3, ly_ - 6, (lx_ - 3) + (7) - 1, ly_ - 6, c_gold)
        fell(cv, lx_, ly_, 4, 5, c_red)
        cv.line(lx_ - 2, ly_ - 3, lx_ - 2, (ly_ - 3) + (7) - 1, c_red_d)
        cv.line(lx_ + 2, ly_ - 3, lx_ + 2, (ly_ - 3) + (7) - 1, c_red_d)
        cv.line(lx_ - 3, ly_ - 1, lx_ - 3, (ly_ - 1) + (3) - 1, c_red_m)
        cv.line(lx_ - 3, ly_ + 5, (lx_ - 3) + (7) - 1, ly_ + 5, c_gold)
        dx2 = int(s64(g * 1.6 + 3.3) * 1.5)
        cv.line(lx_, ly_ + 6, lx_ + dx2, ly_ + 9, c_gold)
        cv.px(lx_ + dx2, ly_ + 9, c_red)
        cv.glow(lx_ - 1, ly_, c_amber_hi, c_amber_d)

    # ---------------- 交互 ----------------
    def command(self, cmd):
        t = cmd.get("t")
        if t in ("launch", "fire"):
            self._launch()
        elif t in ("burst", "boom"):
            self._spawn_burst(random.randint(70, 190), random.randint(44, 86),
                              random.randrange(9), random.randrange(8), 1.05)
        elif t in ("hop", "jump"):
            if self.bmp is not None:
                if self.lhop <= 0:
                    self.lhop = LION_HOP_T
            else:
                if self.lion_turn <= 0 and self.lion_hop <= 0:
                    self.lion_hop = 26.0
                if self.child_hop <= 0:
                    self.child_hop = 12.0
        elif t in ("lift", "stand"):
            # 前面的人（狮子）跃起到高处定格后落下；后面的人（小朋友）原地举臂托举
            self.lift_t = 60.0
            self.child_hop_y = 0.0
        elif t in ("bow", "greet"):
            # 舞狮作揖：表演中重演一遍；走入中就地停下开演
            if self.bmp is not None:
                self.lbow_req = True
        elif t == "reset":
            self.parts = []
            self.rockets = []
            self.flashes = []
            self.pending = []
            self.lion_x = 132.0
            self.lion_dir = 1
            self.lion_ph = 0.0
            self.lion_turn = 0.0
            self.lion_flip = False
            self.lion_hop = 0.0
            self.lion_hop_y = 0.0
            self.lion_tuck = 0.0
            self.hop_cd = 30.0
            self.child_x = 198.0
            self.child_dir = 1
            self.child_hop = 0.0
            self.child_hop_y = 0.0
            self.next_kind = 0
            self.launch_t = 8.0
            # 舞狮贴片状态机复位
            self.lx = LION_HOME_X
            self.lmode = "enter"
            self.lt = 0.0
            self.lfr = "lion_a"
            self.lbob = 0
            self.lhop = 0.0
            self.lbow_req = False

    def actions(self):
        acts = [
            {"k": "launch", "label": "放一朵烟花", "icon": "rocket"},
            {"k": "burst", "label": "空中开花", "icon": "burst"},
        ]
        if self.bmp is not None:
            acts.append({"k": "bow", "label": "舞狮作揖", "icon": "lion"})
            acts.append({"k": "hop", "label": "舞狮跃起", "icon": "jump"})
        else:
            acts.append({"k": "hop", "label": "舞狮跃起", "icon": "lion"})
        acts.append({"k": "reset", "label": "重置", "style": "danger"})
        return acts

    def state(self):
        return {"count": len(self.parts)}

    def teardown(self):
        self.parts = []
        self.rockets = []
        self.flashes = []
        self.pending = []
        self.bg = None
        self.bmp = None        # 释放 115KB 背景 + ~124KB 贴片
        self.lspr = {}
