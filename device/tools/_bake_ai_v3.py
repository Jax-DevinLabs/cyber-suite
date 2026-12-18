# -*- coding: utf-8 -*-
"""_bake_ai_v3.py —— 48 帧平滑版全量重建。
- 鲸鲨：重抽 48 帧（240 画布 scale0.62 同原配方）+ 原 hue-map/Canny 清洗（保住已认可外观）
- 水母/河豚：jelly2/puffer2 重抽 48 帧 + 轻阈值清洗（同 v2 已认可外观）
- 小鱼：沿用 clean_fish2 24 帧 ×2（已 30fps，不动）
- 引擎侧配套：FRAMES 48/48/48/24，spawn s 0.7，prewarm 48 帧全量
- bin 预计 ~2.0MB。临时脚本。"""
import os, subprocess, cv2, numpy as np

BASE = r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_douyin_ref/gen"
DEV = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
THEME = os.path.join(DEV, "firmware", "themes", "bikini")
N = 48
BASE_BIN_COMMIT = "3ca4ac5"

CROP = {
    "jelly2": ((20, 0, 700, 690), 90),
    "puffer2": ((150, 120, 600, 570), 60),
}
# 鲸鲨清洗目标色相（复刻 _clean_ai_frames.py，青）
WHALE_TARGET = (90, 230, 255)


def imread_u(path):
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def imwrite_u(path, im):
    ok, buf = cv2.imencode(os.path.splitext(path)[1], im)
    assert ok, path
    buf.tofile(path)


def extract_jp():
    """jelly2/puffer2: 48 帧裁剪窗→目标高→轻阈值。"""
    import cv2
    for key, ((x0, y0, x1, y1), th) in CROP.items():
        cap = cv2.VideoCapture(os.path.join(BASE, key + ".mp4"))
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        step = (n - 8) // (N - 1)
        dst = os.path.join(BASE, "clean48_" + key)
        os.makedirs(dst, exist_ok=True)
        for k in range(N):
            fi = 4 + k * step
            cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
            ok, f = cap.read()
            assert ok, (key, fi)
            c = f[y0:y1, x0:x1]
            scale = th / c.shape[0]
            c = cv2.resize(c, (int(c.shape[1] * scale + 0.5), th), interpolation=cv2.INTER_AREA)
            s = c.astype(int).max(2)
            keep = s > 40
            c = c.copy()
            c[keep == 0] = 0
            imwrite_u(os.path.join(dst, "%s_%02d.png" % (key, k)), c)
        cap.release()
        print(key, "48 frames extracted+cleaned")


def extract_whale48():
    """whale_roll.mp4 重抽 48 帧 → 240 画布(scale0.62) → hue-map+ Canny 清洗
    （逐行复刻 _clean_ai_frames.py 的 whale 分支，保外观）。"""
    import av
    from PIL import Image
    src = os.path.join(BASE, "whale_roll.mp4")
    raw_dir = os.path.join(BASE, "ai_whale48")
    os.makedirs(raw_dir, exist_ok=True)
    c = av.open(src); st = c.streams.video[0]
    total = st.frames or 120
    idxs = set(int(total * i / N) for i in range(N))
    got = 0
    for i, fr in enumerate(c.decode(video=0)):
        if i in idxs:
            im = fr.to_image().convert("RGB")
            small = im.resize((148, 148), Image.LANCZOS)
            canvas = Image.new("RGB", (240, 240), (0, 0, 0))
            canvas.paste(small, ((240 - 148) // 2, (240 - 148) // 2))
            canvas.save(os.path.join(raw_dir, "whale_%02d.png" % got))
            got += 1
        if got >= N:
            break
    c.close()
    print("whale raw 48 frames")

    # ---- 清洗：复刻 _clean_ai_frames.py whale 分支 ----
    tr, tg, tb = WHALE_TARGET
    dst = os.path.join(BASE, "clean48_whale")
    os.makedirs(dst, exist_ok=True)
    tgt = np.array([tr, tg, tb], np.float32)
    tgt = tgt / (np.linalg.norm(tgt) + 1e-6)
    for k in range(N):
        im = np.array(Image.open(os.path.join(raw_dir, "whale_%02d.png" % k)).convert("RGB"))
        lum = im.max(2).astype(np.float32)
        pxn = im.astype(np.float32) / (np.linalg.norm(im.astype(np.float32), axis=2, keepdims=True) + 1e-6)
        sim = (pxn * tgt).sum(2)
        keep = (lum > 45) & (sim > 0.55)
        m = keep.astype(np.uint8) * 255
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        lu = cv2.medianBlur(lum.astype(np.uint8), 3).astype(np.float32)
        lu = lu * (m > 0)
        edge = cv2.Canny(lu.astype(np.uint8), 40, 100)
        edge = cv2.dilate(edge, np.ones((2, 2), np.uint8))
        lu = lu * (edge > 0)
        out = np.zeros_like(im)
        for ci, tv in enumerate((tr, tg, tb)):
            out[:, :, ci] = np.clip(lu * (tv / 255.0), 0, 255).astype(np.uint8)
        Image.fromarray(out).save(os.path.join(dst, "whale_%02d.png" % k))
    print("whale 48 cleaned")


def bake():
    raw = subprocess.run(["git", "-C", DEV, "show", "%s:device/firmware/themes/bikini/bikini_sprites.bin" % BASE_BIN_COMMIT],
                         capture_output=True, check=True).stdout
    blob = bytearray(raw)
    print("base bin:", len(blob))

    import importlib.util
    spec = importlib.util.spec_from_file_location("oldidx", os.path.join(THEME, "bikini_index.py"))
    old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
    SPR = {k: v for k, v in old.SPRITES.items() if not k.startswith(("ai_", "sb_1", "pj_1"))}

    def rgb565(r, g, b):
        return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)

    def append_frames(src_dir, name_pat, key_fmt, n_frames, mirror=False):
        for k in range(n_frames):
            im = imread_u(os.path.join(src_dir, name_pat % k))
            if mirror:
                im = cv2.flip(im, 1)
            s = im.astype(int).sum(2)
            ys, xs = np.where(s > 45)
            if len(xs):
                x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
                im = im[y0:y1 + 1, x0:x1 + 1]
            dh, dw = im.shape[:2]
            ax, ay = 120 - dw // 2, 120 - dh
            off = len(blob)
            for y in range(dh):
                for x in range(dw):
                    bb, gg, rr = im[y, x]
                    r, g, b = int(rr), int(gg), int(bb)
                    v = rgb565(r, g, b) if (r + g + b) > 40 else 0
                    blob.append(v >> 8); blob.append(v & 0xFF)
            SPR[key_fmt % k] = (dw, dh, off, ax, ay)
        print(key_fmt, n_frames, "frames appended")

    append_frames(os.path.join(BASE, "clean48_whale"), "whale_%02d.png", "ai_whale_%d", N)
    append_frames(os.path.join(BASE, "clean48_jelly2"), "jelly2_%02d.png", "ai_jelly_%d", N)
    append_frames(os.path.join(BASE, "clean48_puffer2"), "puffer2_%02d.png", "ai_puffer_%d", N)
    append_frames(os.path.join(BASE, "clean_fish2"), "fish2_%02d.png", "ai_fish_%d", 24)
    append_frames(os.path.join(BASE, "clean_fish2"), "fish2_%02d.png", "ai_fishm_%d", 24, mirror=True)

    with open(os.path.join(THEME, "bikini_sprites.bin"), "wb") as f:
        f.write(blob)
    lines = ["# -*- coding: utf-8 -*-", "# 自动生成：精灵索引 name -> (w,h,offset,ax,ay)", "SPRITES = {"]
    for k2, v in sorted(SPR.items()):
        lines.append("    %r: %r," % (k2, v))
    lines.append("}")
    lines.append("SPR_SIZE = %d" % len(blob))
    open(os.path.join(THEME, "bikini_index.py"), "w").write("\n".join(lines) + "\n")
    print("bin:", len(blob), "bytes, keys:", len(SPR))


def montage():
    for key, pat in (("whale", "clean48_whale"), ("jelly2", "clean48_jelly2"), ("puffer2", "clean48_puffer2")):
        tiles = [imread_u(os.path.join(BASE, pat, "%s_%02d.png" % (key, k))) for k in range(N)]
        h = max(t.shape[0] for t in tiles)
        tiles = [cv2.copyMakeBorder(t, 0, h - t.shape[0], 0, 1, cv2.BORDER_CONSTANT, value=(25, 25, 25)) for t in tiles]
        rows = [np.hstack(tiles[r * 12:(r + 1) * 12]) for r in range(4)]
        imwrite_u(os.path.join(BASE, key + "_48_check.png"), np.vstack(rows))
    print("montages saved")


if __name__ == "__main__":
    extract_jp()
    extract_whale48()
    montage()
    bake()
