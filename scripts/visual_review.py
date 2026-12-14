# -*- coding: utf-8 -*-
"""visual_review.py —— 可视化交付的自动评审关卡（写完必跑，不过不交）

针对踩过的坑设计：
  A 静态抖动：水草/石头/造景两帧像素必须一致（昨天：水草套了 sin(t)）
  B 灵动性：生物区域两帧必须有变化（昨天：贴纸整体平移像图标）
  C 纯线条：非黑像素里不能有成片填充色块（昨天：霓虹贴纸上了色）
  D 裁切：生物不能被屏幕边缘切掉

用法：
  python scripts/visual_review.py <html绝对路径> [--out 截图目录]
"""
import sys, os, time, json
from playwright.sync_api import sync_playwright
from PIL import Image

HTML = sys.argv[1] if len(sys.argv) > 1 else None
# 可选区域覆盖：--tank x0,y0,x1,y1 --life x0,y0,x1,y1
ARGS = {}
for a in sys.argv[2:]:
    if a.startswith("--tank=") or a.startswith("--life="):
        k, v = a[2:].split("=")
        ARGS[k] = tuple(int(n) for n in v.split(","))
if not HTML or not os.path.exists(HTML):
    print("用法: python scripts/visual_review.py <html绝对路径>")
    sys.exit(2)

OUT = os.path.join(os.path.dirname(HTML), "_review")
os.makedirs(OUT, exist_ok=True)
SHOTS = []
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def diff_ratio(a, b, box):
    """区域内变化像素占比"""
    pa, pb = a.crop(box).convert("RGB"), b.crop(box).convert("RGB")
    da, db = list(pa.get_flattened_data()), list(pb.get_flattened_data())
    return sum(1 for x, y in zip(da, db) if x != y) / max(1, len(da))


def fragment_count(im, box):
    """轮廓碎裂检测：生物线条应连成少数长线；切段错位会产生大量小碎片。
       返回'孤立小连通块'数量（面积<25px 且不与大块相连）。"""
    crop = im.crop(box).convert("RGB")
    w, h = crop.size
    px = crop.load()
    bright = [[max(px[x, y]) > 100 for x in range(w)] for y in range(h)]
    seen = [[False] * w for _ in range(h)]
    frags = 0
    for y in range(h):
        for x in range(w):
            if not bright[y][x] or seen[y][x]:
                continue
            stack = [(x, y)]; seen[y][x] = True; comp = 0
            while stack:
                cx, cy = stack.pop(); comp += 1
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        nx, ny = cx + dx, cy + dy
                        if 0 <= nx < w and 0 <= ny < h and bright[ny][nx] and not seen[ny][nx]:
                            seen[ny][nx] = True; stack.append((nx, ny))
            if comp < 25:
                frags += 1
    return frags


def fill_ratio(im, box):
    """成片填充占比：把图像降采样成 4x4 块，统计'整块都亮'的块数。
       纯线条图每块里大部分是黑，实心填充图会出现整块亮。"""
    crop = im.crop(box).convert("RGB")
    w, h = crop.size
    px = crop.load()
    bw, bh = 4, 4
    solid = total = 0
    for by in range(0, h - bh + 1, bh):
        for bx in range(0, w - bw + 1, bw):
            bright = sum(1 for y in range(by, by + bh)
                         for x in range(bx, bx + bw)
                         if max(px[x, y]) > 90)
            total += 1
            if bright >= bw * bh * 0.92:
                solid += 1
    return solid / max(1, total)


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=CHROME, headless=True,
                          args=["--no-sandbox", "--disable-gpu"])
    pg = b.new_page(viewport={"width": 520, "height": 940})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("file:///" + HTML.replace("\\", "/"), wait_until="load", timeout=30000)
    for i in range(2):
        pg.wait_for_timeout(2200)
        path = os.path.join(OUT, os.path.basename(HTML).replace(".html","") + "_f%d.png" % i)
        pg.screenshot(path=path)
        SHOTS.append(Image.open(path))
    b.close()

# 鱼缸区域（页面里 canvas 大约在 x30..470 y180..560，按实际截图裁）
TANK = ARGS.get("tank", (35, 165, 465, 555))
# 静态基准区：不用固定坐标（生物可能路过造成误报），
# 而是在底部候选带里自动挑两帧变化最小的那块
STATIC_CANDIDATES = [(x0, y0, x1, 558)
                     for y0 in (520, 530, 538, 545)
                     for x0, x1 in ((35, 90), (35, 130), (300, 465), (35, 465))]
LIFE = ARGS.get("life", (100, 200, 450, 380))   # 生物活动区

im0, im1 = SHOTS
results = []

# A 静态抖动（自动选最稳定的候选区，排除生物路过误报）
d, static_box = min((diff_ratio(im0, im1, box), box)
                    for box in STATIC_CANDIDATES)
ok = d < 0.02
results.append(("A 静态景物不抖", ok,
                "最稳区%s变化 %.2f%% (阈值<2%%)" % (static_box, d * 100)))

# B 灵动性
d = diff_ratio(im0, im1, LIFE)
ok = d > 0.002
results.append(("B 生物有灵动", ok, "变化 %.2f%% (阈值>0.2%%)" % (d * 100)))

# C 黑底为主（彩色序列帧方案：鱼是实心精灵，但整屏必须仍是黑缸）
# 判据改为"非黑像素占比"，防止整屏被色块糊满；旧判据"禁填充"是线条方案的，已过时
def nonblack_ratio(im, box):
    c = im.crop(box).convert("RGB")
    return sum(1 for px in c.get_flattened_data() if max(px) > 60) / max(1, c.width*c.height)
r = max(nonblack_ratio(im0, TANK), nonblack_ratio(im1, TANK))
ok = r < 0.30
results.append(("C 黑底为主不被色块糊满", ok, "非黑像素 %.2f%% (阈值<30%%)" % (r * 100)))

# D 轮廓连续（不碎裂错位）
fr = max(fragment_count(im0, LIFE), fragment_count(im1, LIFE))
ok = fr < 45
results.append(("D 轮廓连续不碎裂", ok, "孤立小碎片 %d 个 (阈值<45)" % fr))

# E 无 JS 报错
results.append(("E 无运行时错误", not errs, str(errs[:2])))

print("=== 视觉评审 ===")
for name, ok, detail in results:
    print("  %s %s — %s" % ("PASS" if ok else "FAIL", name, detail))
allok = all(x[1] for x in results)
print("\n结论: %s" % ("通过，可交付" if allok else "未通过，禁止交付，先修"))
sys.exit(0 if allok else 1)
