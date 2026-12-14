# -*- coding: utf-8 -*-
# aquarium/near_sprites.py —— 6 种小鱼的"近档"点阵精灵（22×9）
#
# 参考：docs/refs/orange_tank.mp4 放大后的单鱼姿态
#   · 纺锤身（长宽比 ~2.5:1）
#   · 大扇尾、尾色比身浅
#   · 小背鳍、单黑眼
#   · 花纹是识别关键（纵带 / 红头 / 红腹 / 横纹 / 金线 / 斑点）
#
# 字符：d=身 l=亮腹 f=鳍尾 a=花纹 e=黑眼 w=眼白 空格=透明
# 鱼头朝右；翻转由绘制端镜像。

W = 22
H = 9


def _blank():
    return [[" "] * W for _ in range(H)]


def _ellipse(g, cx, cy, rx, ry, ch):
    for y in range(H):
        for x in range(W):
            dx = (x - cx) / float(rx)
            dy = (y - cy) / float(ry)
            if dx * dx + dy * dy <= 1.0:
                g[y][x] = ch


def _tail(g):
    """左侧 V 形大扇尾：尾根窄(x=6)、尾尖上下张开(x=0)，中间镂空"""
    g[4][6] = "f"
    g[4][5] = "f"
    for x in range(4, -1, -1):
        half = 3 - x // 2          # x=4->1, 3->1, 2->2, 1->2, 0->3
        top = 4 - half
        bot = 4 + half
        g[top][x] = "f"
        g[bot][x] = "f"
        if x <= 1:                 # 尾尖中部填一点，读作扇形不是叉子
            g[4][x] = "f"
        # 扇形内部稀疏填充，避免只有两根叉
        if x <= 2:
            g[4 - max(0, half - 1)][x] = "f"
            g[4 + max(0, half - 1)][x] = "f"


def _base(rx=8, ry=3):
    g = _blank()
    # 纺锤身：中段最宽、头尖、尾细（用逐列半高）
    prof = {6: 1, 7: 2, 8: 2, 9: 3, 10: 3, 11: 3,
            12: 3, 13: 3, 14: 3, 15: 3, 16: 2, 17: 2, 18: 1, 19: 0}
    for x, half in prof.items():
        for y in range(4 - half, 5 + half):
            g[y][x] = "d"
    _tail(g)
    # 亮腹：下缘一条
    for x in range(7, 18):
        if g[6][x] == "d":
            g[6][x] = "l"
    # 背鳍：小三角（贴在背上）
    for x, y in ((9,1),(10,1),(11,1),(12,1),(10,2),(11,2)):
        g[y][x] = "f"
    # 眼：白点 + 黑瞳（靠上）
    g[3][17] = "w"
    g[3][18] = "e"
    return g


def _stripe(g, ys, x0, x1, ch="a"):
    for y in ys:
        for x in range(x0, x1):
            if g[y][x] in ("d", "l"):
                g[y][x] = ch


def build(kid):
    """返回近档点阵（list[str]），鱼头朝右。"""
    if kid == "neon":            # 红绿灯：蓝绿纵带 + 红腹 + 红尾
        g = _base()
        _stripe(g, (3,), 7, 18)          # 荧光纵带
        _stripe(g, (6,), 8, 17)          # 红腹
        g[4][0] = "a"; g[5][1] = "a"
    elif kid == "rummy":         # 红鼻剪刀：红头 + 尾柄黑白纹
        g = _base()
        _stripe(g, (2, 3, 4, 5), 17, 20)
        for y in range(3, 6):
            g[y][3] = "w"
            g[y][5] = "e"
    elif kid == "cardinal":      # 宝莲灯：整条红腹压蓝带
        g = _base()
        _stripe(g, (3,), 7, 18)
        _stripe(g, (5, 6), 7, 18)
    elif kid == "zebra":         # 斑马鱼：蓝金横纹
        g = _base()
        for x in (9, 12, 15):
            for y in (2, 3, 4, 5):
                if g[y][x] in ("d", "l"):
                    g[y][x] = "a"
    elif kid == "wcm":           # 白云金丝：金纵带 + 红臀鳍
        g = _base()
        _stripe(g, (3,), 7, 18)
        _stripe(g, (6,), 8, 16)
    elif kid == "pea":           # 巧克力娃娃：圆球身 + 黑斑 + 短尾
        g = _blank()
        _tail(g)
        _ellipse(g, 12, 4, 6, 4, "d")
        for x, y in ((9, 2), (13, 3), (10, 5), (14, 6), (8, 4)):
            g[y][x] = "a"
        g[3][17] = "w"; g[3][18] = "e"
    else:
        g = _base()
    return ["".join(row) for row in g]


# 模块加载时生成一次，运行时零分配
NEAR = {kid: build(kid) for kid in
        ("neon", "rummy", "cardinal", "zebra", "wcm", "pea")}


def palette(cv, kid):
    """转义字符 → 设备色。h=外光晕，edge=亮边。"""
    P = {
        "neon":     ((130, 235, 255), (215, 250, 255), (120, 205, 255), (255, 70, 70)),
        "rummy":    ((150, 172, 190), (210, 225, 235), (185, 200, 215), (255, 70, 70)),
        "cardinal": ((95, 155, 255), (190, 220, 255), (100, 160, 255), (255, 65, 65)),
        "zebra":    ((150, 205, 255), (240, 248, 255), (160, 210, 255), (255, 220, 90)),
        "wcm":      ((255, 215, 105), (255, 245, 200), (255, 220, 120), (255, 90, 70)),
        "pea":      ((235, 200, 110), (255, 235, 180), (240, 210, 130), (70, 55, 40)),
    }
    body, light, fin, accent = P[kid]
    return {
        "d": cv.rgb(*body),
        "l": cv.rgb(*light),
        "f": cv.rgb(*fin),
        "a": cv.rgb(*accent),
        "e": cv.rgb(12, 18, 28),
        "w": cv.rgb(255, 255, 255),
        "h": cv.rgb(body[0] // 3, body[1] // 3, body[2] // 3),
        "edge": cv.rgb(min(255, int(body[0] * 1.55) + 20),
                       min(255, int(body[1] * 1.55) + 20),
                       min(255, int(body[2] * 1.55) + 20)),
    }
