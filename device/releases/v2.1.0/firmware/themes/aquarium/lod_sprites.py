# -*- coding: utf-8 -*-
# lod_sprites.py —— 中档 / 远档点阵（从近档手工降采样，不是自动缩放）
#
# 三档分工（实测 docs/景深复刻规范）：
#   远  5x3  两色    2-8px
#   中 13x6  三色   10-18px
#   近 22x9  五色   20-28px（在 near_sprites.py）
#
# 降采样原则：保住"一眼能认出是哪种鱼"的特征，其余全砍。
#   neon     蓝带+红腹
#   rummy    红头+银身
#   cardinal 蓝身+整条红腹
#   zebra    蓝金横纹
#   wcm      金线+红臀
#   pea      圆球+黑斑

MID_W, MID_H = 13, 6
FAR_W, FAR_H = 9, 4

# 中档：d=身 l=亮 a=花纹 f=鳍尾 e=眼（无白眼高光）
MID = {
    "neon": (
        "   fffd    ",
        " fddaaaad  ",
        "fddaaaaae  ",
        " fddaaaad  ",
        "   fllf    ",
        "    f      ",
    ),
    "rummy": (
        "   fffd    ",
        " fddddaa   ",
        "fddddaaae  ",
        " fddddaa   ",
        "   fllf    ",
        "    f      ",
    ),
    "cardinal": (
        "   fffd    ",
        " fdddddd   ",
        "fddaaaaae  ",
        "fddaaaaaa  ",
        "   aaaaf   ",
        "    f      ",
    ),
    "zebra": (
        "   fffd    ",
        " fdadadd   ",
        "fdadadae   ",
        " fdadadd   ",
        "   flfl    ",
        "    f      ",
    ),
    "wcm": (
        "   fffd    ",
        " fdddddd   ",
        "fddaaaaae  ",
        " fdddddd   ",
        "   alla f  ",
        "    f      ",
    ),
    "pea": (
        "    fff    ",
        "  fddddf   ",
        " fdaadae   ",
        " fddaddf   ",
        "  fdddf    ",
        "   ff      ",
    ),
}

# 远档：8x4，两色，但保住 V 尾 + 身形（缩到 7px 仍能认出是鱼）
FAR = {
    "neon":     ("  ff   d ", " fffdaaad", "  f  daaa", "   fllf  "),
    "rummy":    ("  ff   d ", " fffdddaa", "  f  daaa", "   fllf  "),
    "cardinal": ("  ff   d ", " fffddddd", "  f  daaa", "   aaaaf "),
    "zebra":    ("  ff   d ", " fffdadad", "  f  dad ", "   flflf "),
    "wcm":      ("  ff   d ", " fffddddd", "  f  daaa", "   alla f"),
    "pea":      ("   fff   ", "  fdaaf  ", "  fdddf  ", "   fff   "),
}

def palette(cv, kid, near_pal):
    """中/远档调色板：复用近档的色，但压低到对应层的亮度"""
    body = near_pal["d"]
    # 从 RGB565 解出 r/g/b 再按比例压暗
    r = (body >> 11) & 0x1F
    g = (body >> 5) & 0x3F
    b = body & 0x1F
    mid = cv.rgb(r * 255 // 31 * 85 // 100,
                 g * 255 // 63 * 85 // 100,
                 b * 255 // 31 * 85 // 100)
    far = cv.rgb(r * 255 // 31 * 68 // 100,
                 g * 255 // 63 * 68 // 100,
                 b * 255 // 31 * 68 // 100)
    accent = near_pal["a"]
    ar = (accent >> 11) & 0x1F
    ag = (accent >> 5) & 0x3F
    ab = accent & 0x1F
    mid_a = cv.rgb(ar * 255 // 31 * 85 // 100,
                   ag * 255 // 63 * 85 // 100,
                   ab * 255 // 31 * 68 // 100)
    far_a = cv.rgb(ar * 255 // 31 * 68 // 100,
                   ag * 255 // 63 * 68 // 100,
                   ab * 255 // 31 * 60 // 100)
    h = cv.rgb(r * 255 // 31 * 14 // 100,
               g * 255 // 63 * 14 // 100,
               b * 255 // 31 * 14 // 100)
    return {
        "mid": {"d": mid, "l": mid, "a": mid_a, "f": mid,
                "e": near_pal["e"], "h": h, "edge": mid},
        "far": {"d": far, "a": far_a, "l": far, "f": far,
                "e": far, "h": 0, "edge": far},
    }
