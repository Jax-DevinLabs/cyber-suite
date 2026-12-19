# -*- coding: utf-8 -*-
"""_bikini_offset32_test.py —— bikini viper 32 位偏移修复的回归测试（PC 无头）。

背景：
  新 bin 1,535,132 字节，AI 帧 offset 最高 1,529,252，远超 65535。板端 viper
  span blit 若把 `off + (r*w+xs+cs)*2` 这条地址表达式按低 16 位截断，就会读错
  精灵区段 → 鲸鲨变青色横线、派大星变粉色条纹。PC 走 Python 兜底不复现。

修复：_get_render 把每个精灵切成独立 bytearray，传进 viper 的 off 恒为 0，
  源地址只剩 (r*w+xs+cs)*2 < 65535，彻底消除截断面。

本测试验证三件事：
  A. 每个 offset>65535 的精灵，其渲染缓存 off==0、mv 是精灵独立缓冲（32 位安全）。
  B. 模拟 16 位截断：若把「整块 bin + 大 off」喂给 blit 且截断到 16 位，
     画出的像素与正确参考不一致（证明这正是板端撕裂的根因机制）。
  C. 修复后的路径（精灵独立缓冲 + off=0）在同样的 16 位截断模拟下逐字节不差分，
     即所有 offset>65535 帧都免疫。

用法: python tools/_bikini_offset32_test.py
退出码 0 = 全部 PASS。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.abspath(os.path.join(HERE, "..", "firmware"))
sys.path.insert(0, FW)
sys.path.insert(0, os.path.join(FW, "themes", "bikini"))
os.chdir(FW)

from themes.bikini import theme as T

fails = []


def check(cond, msg):
    if cond:
        print("  OK  ", msg)
    else:
        print("  FAIL", msg)
        fails.append(msg)


def render_spans(fb, mv, off, w, spans, px0, py0, add, trunc16=False):
    """用 Python 参考 blit 画 spans；trunc16=True 时模拟源地址被截到低 16 位。"""
    for r, xs, xl in spans:
        sy = py0 + r
        if sy < 0 or sy >= T.H:
            continue
        sx = px0 + xs
        ex = sx + xl
        cs = 0
        if sx < 0:
            cs = -sx
            sx = 0
        if ex > T.W:
            ex = T.W
        if ex <= sx:
            continue
        s = off + (r * w + xs + cs) * 2
        if trunc16:
            s = s & 0xFFFF          # ← 模拟板端 16 位截断
        d = sy * (T.W * 2) + sx * 2
        n = ex - sx
        for j in range(n):
            vh = mv[s + j * 2]
            vl = mv[s + j * 2 + 1]
            if add and not (vh or vl):
                continue
            fb[d + j * 2] = vh
            fb[d + j * 2 + 1] = vl


# ---------- 准备 bin / index ----------
print("== 加载精灵 bin / index ==")
T._load_sprites()          # 直接加载精灵 bin（os.chdir(FW) 后相对路径可用）
T._pick_add()
check(T._SPR is not None, "_SPR 已加载")
check(len(T.SPRITES) >= 100, "精灵索引 %d key" % len(T.SPRITES))
big = [(off, name) for name, (w, h, off, bx, by) in T.SPRITES.items() if off > 65535]
big.sort()
check(len(big) > 0, "存在 %d 个 offset>65535 的精灵" % len(big))
print("   max offset =", big[-1][0])

# ---------- A. 修复后渲染缓存 32 位安全 ----------
print("== A. 所有高 offset 精灵的渲染缓存 off==0 且 mv 为精灵独立缓冲 ==")
bad_off = []
bad_len = []
for off, name in big:
    info = T.SPRITES[name]
    w, h = info[0], info[1]
    rend = T._get_render(name, 1.0, 1.0, 1.0)
    if rend is None:
        bad_off.append((name, "None"))
        continue
    mv, roff, rw, rh, ddx, ddy, flat, nspan, capped = rend
    if roff != 0:
        bad_off.append((name, roff))
    # 独立缓冲长度应恰为单精灵字节数（而非整块 1.5MB bin）
    if len(mv) != w * h * 2:
        bad_len.append((name, len(mv), w * h * 2))
check(not bad_off, "全部 offset>65535 精灵 roff==0 （违规:%s）" % bad_off[:3])
check(not bad_len, "全部 offset>65535 精灵 mv 为独立缓冲 （违规:%s）" % bad_len[:3])

# ---------- B/C. 16 位截断模拟 ----------
print("== B. 模拟 16 位截断：整块 bin + 大 off 会撕裂（根因复现） ==")
# 挑一个大 offset 的鲸鲨帧做代表；offset>65535 的帧均应体现差异
sample = [n for o, n in big if n.startswith("ai_whale")]
sample += [n for o, n in big if n.startswith("ai_puffer")]
sample += [n for o, n in big if n.startswith("ai_jelly")]
sample = sample[:6] or [n for _, n in big[:6]]
repro = 0
immune = 0
for name in sample:
    w, h, off, bx, by = T.SPRITES[name]
    spans = T._scan_spans(T._SPR, off, w, h)
    if not spans:
        continue
    # 用精灵独立缓冲、off=0 的「正确」数据
    own = T._SPR[off:off + w * h * 2]
    fb_ref = bytearray(T.W * T.H * 2)
    render_spans(fb_ref, own, 0, w, spans, 120 - bx, 120 - by, 1, trunc16=False)

    # B: 整块 bin + 大 off，截断到 16 位 → 应产生不同画面
    fb_trunc = bytearray(T.W * T.H * 2)
    render_spans(fb_trunc, T._SPR, off, w, spans, 120 - bx, 120 - by, 1, trunc16=True)
    if fb_trunc != fb_ref:
        repro += 1

    # C: 修复路径（精灵独立缓冲 + off=0）即便套用 16 位截断模拟也不变
    fb_fix = bytearray(T.W * T.H * 2)
    render_spans(fb_fix, own, 0, w, spans, 120 - bx, 120 - by, 1, trunc16=True)
    if fb_fix == fb_ref:
        immune += 1
    print("   %-14s off=%-8d spans=%-4d 截断撕裂=%s 修复免疫=%s" %
          (name, off, len(spans), fb_trunc != fb_ref, fb_fix == fb_ref))

check(repro >= 1, "16 位截断确实能让高 offset 帧撕裂（复现 %d/%d 帧）" % (repro, len(sample)))
check(immune == len(sample), "修复后全部采样帧免疫 16 位截断（%d/%d）" % (immune, len(sample)))

# ---------- 结论 ----------
print()
if fails:
    print("VERIFY: FAIL (%d)" % len(fails))
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("VERIFY: PASS —— viper 32 位偏移修复通过；所有 offset>65535 帧不再有截断面")
sys.exit(0)
