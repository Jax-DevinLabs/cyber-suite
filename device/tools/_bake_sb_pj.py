# -*- coding: utf-8 -*-
"""_bake_sb_pj.py —— 海绵宝宝/派大星 AI 视频帧烘焙。
视频（AI 生成，镜头固定）→ 固定裁剪窗 → 去地面线 → 缩放到目标高度 →
追加进 bikini_sprites.bin，key = ai_sb_0..11 / ai_pj_0..11。
ax = BK - w//2（水平居中，复用 _draw_static 语义）；临时脚本。"""
import os, cv2, numpy as np

BASE = r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_douyin_ref/gen"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "firmware", "themes", "bikini")
OUT = os.path.normpath(OUT)

N_FRAMES = 12

# 每组：视频名、固定裁剪窗 (x0,y0,x1,y1)、目标高度
CONF = {
    "sb": ("sb_idle.mp4", (130, 110, 650, 758), 80),
    "pj": ("pj_idle.mp4", (130, 140, 650, 700), 76),
}


def erase_ground_line(im):
    """逐行找纯青色地面线（该行青色像素 >40% 宽），擦除这些行±2 内的青色像素。"""
    b, g, r = im[:, :, 0].astype(int), im[:, :, 1].astype(int), im[:, :, 2].astype(int)
    cyan = (b > 140) & (g > 140) & (r < 130)
    h, w = cyan.shape
    line_rows = [y for y in range(h) if cyan[y].sum() > w * 0.4]
    if not line_rows:
        return im, 0
    mask = np.zeros((h, w), bool)
    lo, hi = min(line_rows) - 2, max(line_rows) + 3
    mask[max(0, lo):min(h, hi), :] = cyan[max(0, lo):min(h, hi), :]
    im = im.copy()
    im[mask] = 0
    return im, len(line_rows)


def clean_frame(im):
    """去地面线 + 亮度阈值（黑=透明）+ 单像素去噪。保留多色（黄身/青眼/红领带）。"""
    im, nline = erase_ground_line(im)
    s = im.astype(int).max(2)
    keep = s > 40
    keep = cv2.morphologyEx(keep.astype(np.uint8), cv2.MORPH_OPEN, np.ones((1, 1), np.uint8)) > 0
    out = im.copy()
    out[keep == 0] = 0
    return out, nline


def erase_bottom_teal(im, band=8):
    """缩放后补刀：底部 band 行内按青色色相擦除（缩小后线变暗，全宽检测抓不到）。
    白描边/粉脚 r 通道高不受影响；小气泡一并去掉。"""
    h, w = im.shape[:2]
    b = im[:, :, 0].astype(int); g = im[:, :, 1].astype(int); r = im[:, :, 2].astype(int)
    teal = (g > 70) & (b > 70) & (r < g * 0.75) & (r < b * 0.75)
    mask = np.zeros((h, w), bool)
    mask[h - band:, :] = teal[h - band:, :]
    out = im.copy()
    out[mask] = 0
    return out


def imread_u(path):
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def imwrite_u(path, im):
    ext = os.path.splitext(path)[1]
    ok, buf = cv2.imencode(ext, im)
    assert ok, path
    buf.tofile(path)


def main():
    for key, (vid, (x0, y0, x1, y1), th) in CONF.items():
        cap = cv2.VideoCapture(os.path.join(BASE, vid))
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        crop_w, crop_h = x1 - x0, y1 - y0
        scale = th / crop_h
        dw, dh = int(crop_w * scale + 0.5), th
        os.makedirs(os.path.join(BASE, "ai_" + key), exist_ok=True)
        os.makedirs(os.path.join(BASE, "clean_" + key), exist_ok=True)
        nline_total = 0
        for k in range(N_FRAMES):
            fi = 3 + k * ((n - 6) // (N_FRAMES - 1))
            cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
            ok, f = cap.read()
            if not ok:
                raise SystemExit("read fail %s frame %d" % (vid, fi))
            imwrite_u(os.path.join(BASE, "ai_" + key, "%s_%02d.png" % (key, k)), f)
            c = f[y0:y1, x0:x1]
            c = cv2.resize(c, (dw, dh), interpolation=cv2.INTER_AREA)
            c = erase_bottom_teal(c)
            c, nline = clean_frame(c)
            nline_total += nline
            imwrite_u(os.path.join(BASE, "clean_" + key, "%s_%02d.png" % (key, k)), c)
        cap.release()
        print(key, "video", n, "frames ->", N_FRAMES, "cleaned, size %dx%d, line_rows hit %d/12" % (dw, dh, nline_total))
        print("  montage:", os.path.join(BASE, "clean_" + key, "..", key + "_clean_check.png"))
        # 拼检查图
        tiles = [imread_u(os.path.join(BASE, "clean_" + key, "%s_%02d.png" % (key, k))) for k in range(N_FRAMES)]
        row1 = np.hstack(tiles[:6]); row2 = np.hstack(tiles[6:])
        m = np.vstack([row1, row2])
        m = cv2.copyMakeBorder(m, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=(30, 30, 30))
        imwrite_u(os.path.join(BASE, key + "_clean_check.png"), m)

    # ---- 烘焙追加进 bin ----
    def rgb565(r, g, b):
        return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)

    import importlib.util
    spec = importlib.util.spec_from_file_location("oldidx", os.path.join(OUT, "bikini_index.py"))
    old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
    SPR = dict(old.SPRITES)
    blob = bytearray(open(os.path.join(OUT, "bikini_sprites.bin"), "rb").read())
    BK = 120

    for key in ("sb", "pj"):
        folder = os.path.join(BASE, "clean_" + key)
        im0 = imread_u(os.path.join(folder, "%s_00.png" % key))
        dh, dw = im0.shape[:2]
        ax = BK - dw // 2
        ay = BK - dh
        for k in range(N_FRAMES):
            im = imread_u(os.path.join(folder, "%s_%02d.png" % (key, k)))
            off = len(blob)
            for y in range(dh):
                for x in range(dw):
                    bb, gg, rr = im[y, x]
                    r, g, b = int(rr), int(gg), int(bb)   # uint8 移位会溢出，必须转 int
                    v = rgb565(r, g, b) if (r + g + b) > 40 else 0
                    blob.append(v >> 8); blob.append(v & 0xFF)
            SPR["ai_%s_%d" % (key, k)] = (dw, dh, off, ax, ay)
        print(key, "%d frames appended (%dx%d)" % (N_FRAMES, dw, dh))

    with open(os.path.join(OUT, "bikini_sprites.bin"), "wb") as f:
        f.write(blob)
    lines = ["# -*- coding: utf-8 -*-", "# 自动生成：精灵索引 name -> (w,h,offset,ax,ay)", "SPRITES = {"]
    for k2, v in sorted(SPR.items()):
        lines.append("    %r: %r," % (k2, v))
    lines.append("}")
    lines.append("SPR_SIZE = %d" % len(blob))
    open(os.path.join(OUT, "bikini_index.py"), "w").write("\n".join(lines) + "\n")
    print("bin:", len(blob), "bytes, keys:", len(SPR))


if __name__ == "__main__":
    main()
