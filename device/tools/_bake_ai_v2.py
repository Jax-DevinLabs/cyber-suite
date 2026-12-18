# -*- coding: utf-8 -*-
"""_bake_ai_v2.py —— 纯水族馆版 AI 素材全量重建。
- 基底：矢量段（git 3ca4ac5 的 213,770B bin，fish/weed 等仍保留作回退）
- 追加：ai_whale 24（沿用 clean_whale）+ ai_jelly2→ai_jelly 24（粉）
        + ai_puffer2→ai_puffer 24（橙）+ ai_fish 24 / ai_fishm 24（绿，正向/镜像）
- 移除：ai_sb / ai_pj（老板拍板纯水族馆）
- 全部按最终屏幕尺寸烘焙，引擎 s=1.0 走无缩放快路。临时脚本。"""
import os, subprocess, cv2, numpy as np

BASE = r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_douyin_ref/gen"
DEV = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
THEME = os.path.join(DEV, "firmware", "themes", "bikini")
N = 24
BASE_BIN_COMMIT = "3ca4ac5"

# 视频、固定裁剪窗(x0,y0,x1,y1)、目标高度
CONF = {
    "jelly2": ("jelly2.mp4", (20, 0, 700, 690), 90),
    "puffer2": ("puffer2.mp4", (150, 120, 600, 570), 60),
    "fish2": ("fish2.mp4", (150, 120, 620, 540), 42),
}
# 落盘 key
KEYMAP = {"jelly2": "jelly", "puffer2": "puffer", "fish2": "fish"}


def imread_u(path):
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def imwrite_u(path, im):
    ok, buf = cv2.imencode(os.path.splitext(path)[1], im)
    assert ok, path
    buf.tofile(path)


def clean(im):
    """阈值化（黑=透明）。新素材无彩色伪影，不做色相过滤（保体积）。"""
    s = im.astype(int).max(2)
    keep = (s > 40).astype(np.uint8)
    keep = cv2.morphologyEx(keep, cv2.MORPH_OPEN, np.ones((1, 1), np.uint8)) > 0
    out = im.copy()
    out[keep == 0] = 0
    return out


def extract():
    for key, (vid, (x0, y0, x1, y1), th) in CONF.items():
        cap = cv2.VideoCapture(os.path.join(BASE, vid))
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        step = (n - 8) // (N - 1)
        dst = os.path.join(BASE, "clean_" + key)
        os.makedirs(dst, exist_ok=True)
        for k in range(N):
            fi = 4 + k * step
            cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
            ok, f = cap.read()
            assert ok, (vid, fi)
            c = f[y0:y1, x0:x1]
            scale = th / c.shape[0]
            c = cv2.resize(c, (int(c.shape[1] * scale + 0.5), th), interpolation=cv2.INTER_AREA)
            c = clean(c)
            imwrite_u(os.path.join(dst, "%s_%02d.png" % (key, k)), c)
        cap.release()
        print(key, "extracted", N, "frames")


def montage():
    for key in CONF:
        tiles = [imread_u(os.path.join(BASE, "clean_" + key, "%s_%02d.png" % (key, k))) for k in range(N)]
        h = max(t.shape[0] for t in tiles)
        tiles = [cv2.copyMakeBorder(t, 0, h - t.shape[0], 0, 2, cv2.BORDER_CONSTANT, value=(25, 25, 25)) for t in tiles]
        rows = [np.hstack(tiles[r * 8:(r + 1) * 8]) for r in range(3)]
        m = np.vstack(rows)
        imwrite_u(os.path.join(BASE, key + "_clean2_check.png"), m)
        if key == "fish2":  # 镜像版检查
            fm = [cv2.flip(t, 1) for t in tiles]
            rows = [np.hstack(fm[r * 8:(r + 1) * 8]) for r in range(3)]
            imwrite_u(os.path.join(BASE, "fish2m_check.png"), np.vstack(rows))
    print("montages saved")


def bake():
    # 基底：矢量段 bin
    raw = subprocess.run(["git", "-C", DEV, "show", "%s:device/firmware/themes/bikini/bikini_sprites.bin" % BASE_BIN_COMMIT],
                         capture_output=True, check=True).stdout
    blob = bytearray(raw)
    print("base bin:", len(blob), "bytes")

    import importlib.util
    spec = importlib.util.spec_from_file_location("oldidx", os.path.join(THEME, "bikini_index.py"))
    old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
    SPR = {k: v for k, v in old.SPRITES.items() if not k.startswith(("ai_", "sb_1", "pj_1"))}

    def rgb565(r, g, b):
        return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)

    def append_frames(src_dir, name_pat, key_fmt, mirror=False):
        for k in range(N):
            im = imread_u(os.path.join(src_dir, name_pat % k))
            if mirror:
                im = cv2.flip(im, 1)
            # 逐帧 bbox 裁剪（黑=透明；whale 沿用旧管线约定，_draw_ai 按帧中心对齐）
            s = im.astype(int).sum(2)
            ys, xs = np.where(s > 45)
            if len(xs):
                x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
                im = im[y0:y1 + 1, x0:x1 + 1]
            else:
                x0 = y0 = 0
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
        print(key_fmt, "%d frames (%dx%d%s)" % (N, dw, dh, " mirrored" if mirror else ""))

    # whale：沿用现有 clean_whale（240 画布 bbox，尺寸大）
    append_frames(os.path.join(BASE, "clean_whale"), "whale_%02d.png", "ai_whale_%d")
    append_frames(os.path.join(BASE, "clean_jelly2"), "jelly2_%02d.png", "ai_jelly_%d")
    append_frames(os.path.join(BASE, "clean_puffer2"), "puffer2_%02d.png", "ai_puffer_%d")
    append_frames(os.path.join(BASE, "clean_fish2"), "fish2_%02d.png", "ai_fish_%d")
    append_frames(os.path.join(BASE, "clean_fish2"), "fish2_%02d.png", "ai_fishm_%d", mirror=True)

    with open(os.path.join(THEME, "bikini_sprites.bin"), "wb") as f:
        f.write(blob)
    lines = ["# -*- coding: utf-8 -*-", "# 自动生成：精灵索引 name -> (w,h,offset,ax,ay)", "SPRITES = {"]
    for k2, v in sorted(SPR.items()):
        lines.append("    %r: %r," % (k2, v))
    lines.append("}")
    lines.append("SPR_SIZE = %d" % len(blob))
    open(os.path.join(THEME, "bikini_index.py"), "w").write("\n".join(lines) + "\n")
    print("bin:", len(blob), "bytes, keys:", len(SPR))


if __name__ == "__main__":
    extract()
    montage()
    bake()
