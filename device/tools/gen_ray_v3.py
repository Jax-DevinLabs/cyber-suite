# -*- coding: utf-8 -*-
"""gen_ray_v3.py —— 鳐鱼素材 v3：老素材立体翅膀 + 运行时行波尾巴（老板 2026-12-17 拍板）

老板反馈 v2.5.x 飞毯素材"挥翅像波浪交替、每次挥翅变平板、没立体感"，
且"尾巴画成静态波浪形状没意义，要游动时才甩成波浪"。 resolves:
  1) 翅膀：回到老素材 ray_a/b/c.png（翅膀上扬成弧、立体透视，v2.4 老板最初认可那套），
     裁掉尾巴（y>=600，尾巴根部从此处开始）、逆时针旋转 90° 让头朝左（配合水平游动），
     三帧 a=上扬 / b=平展 / c=下压 恢复真扇翅；
  2) 尾巴：素材不再烘尾巴（裁掉），运行时由 theme.py Ray.draw 用行波方程实时画：
     波从尾根传向尾尖、振幅 |u|^1.6 梯度递增、相位滞后 → 游动时自然甩成波浪。

输入（device/docs/ref/sprites_ray/，1024×1024 纯黑底霓虹线稿，头朝上尾朝下）：
  ray_a.png / ray_b.png / ray_c.png
输出（device/firmware/themes/neon/）：
  ray_a.bin / ray_b.bin / ray_c.bin + _m 镜像 = 6 个 bin（无俯仰档、无尾相）
  sizes.json: {"w": W, "h": H, "tail_x": 身体右端x, "tail_y": 身体中线y}
  （tail_x/tail_y 供运行时接尾巴用）
"""
import json
import os

from PIL import Image, ImageFilter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "device", "docs", "ref", "sprites_ray")
OUT = os.path.join(ROOT, "device", "firmware", "themes", "neon")

TH = 40
PAD = 6
TAIL_CUT_Y = 600      # 老素材尾巴根部 y（扫描确认：y<600 身体盘，y>=600 窄尾）
TARGET_W = 38         # 旋转后体宽（老板 feedback 还要缩 → 48 缩到 38，接近小鱼比例）
MAXF = 7              # 线稿加粗（细线，保持）


def bbox_img(im):
    px = im.load(); w, h = im.size
    x0, y0, x1, y1 = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if r > TH or g > TH or b > TH:
                x0 = min(x0, x); x1 = max(x1, x)
                y0 = min(y0, y); y1 = max(y1, y)
    return (x0, y0, x1 + 1, y1 + 1)


def wipe_watermark(im):
    px = im.load(); w, h = im.size
    for y in range(int(h * 0.92), h):
        for x in range(int(w * 0.90), w):
            px[x, y] = (0, 0, 0)
    return im


def black_point(im, bp=40):
    px = im.load(); w, h = im.size
    k = 255.0 / (255 - bp)
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            px[x, y] = (max(0, int((r - bp) * k)),
                        max(0, int((g - bp) * k)),
                        max(0, int((b - bp) * k)))
    return im


def neon_boost(im, floor=16, gain=2.8):
    lut = [min(255, int(max(0, i - floor) * gain)) for i in range(256)]
    return im.point(lut * 3)


def to565(im):
    im = im.convert("RGB")
    out = bytearray(im.width * im.height * 2)
    px = im.load(); i = 0
    for y in range(im.height):
        for x in range(im.width):
            r, g, b = px[x, y]
            v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
            out[i] = v >> 8; out[i + 1] = v & 0xFF; i += 2
    return bytes(out)


def main():
    os.makedirs(OUT, exist_ok=True)
    frames = ("ray_a", "ray_b", "ray_c")

    # 0) 抹水印 + 黑场清理 + 裁尾巴 + 旋转 90°（头朝上 → 头朝左）
    bodies = {}
    for name in frames:
        im = Image.open(os.path.join(SRC, name + ".png")).convert("RGB")
        im = wipe_watermark(im)
        im = black_point(im)
        body = im.crop((0, 0, im.width, TAIL_CUT_Y))     # 去尾
        bodies[name] = body.rotate(90, expand=True)      # 逆时针90 → 头朝左

    # 1) 统一裁切框（三帧并集 + PAD）
    boxes = {n: bbox_img(im) for n, im in bodies.items()}
    for n, b in boxes.items():
        print("%s bbox = %s" % (n, b))
    ux0 = min(b[0] for b in boxes.values()) - PAD
    uy0 = min(b[1] for b in boxes.values()) - PAD
    ux1 = max(b[2] for b in boxes.values()) + PAD
    uy1 = max(b[3] for b in boxes.values()) + PAD
    fw = next(iter(bodies.values())).width
    fh = next(iter(bodies.values())).height
    crop = (max(0, ux0), max(0, uy0), min(fw, ux1), min(fh, uy1))
    print("统一裁切框 =", crop, "尺寸", (crop[2] - crop[0], crop[3] - crop[1]))

    # 2) 统一裁切 + 加粗 + 缩放 → 体宽 TARGET_W
    cw = crop[2] - crop[0]; ch = crop[3] - crop[1]
    tw = TARGET_W
    th = max(1, round(ch * tw / cw))
    print("统一缩放 %dx%d -> %dx%d" % (cw, ch, tw, th))
    flats = []
    for name in frames:
        im = bodies[name].crop(crop)
        im = im.filter(ImageFilter.MaxFilter(MAXF))
        im = neon_boost(im.resize((tw, th), Image.LANCZOS))
        flats.append(im)

    # 3) 尾巴起点：身体右端中点（裁切框旋转后，头朝左 → 尾根在右侧、中线）
    #    老素材在中线附近身体最窄（尾根处亮线中心 y≈512/1024），旋转后对应 x 最右、y 中线。
    tail_x = tw - 3
    tail_y = th // 2
    sizes = {"w": tw, "h": th, "tail_x": tail_x, "tail_y": tail_y}

    # 4) 输出 6 bin（3 帧 × 镜像）
    for name, im in zip(("ray_a", "ray_b", "ray_c"), flats):
        for mir, mtag in ((False, ""), (True, "_m")):
            im2 = im.transpose(Image.FLIP_LEFT_RIGHT) if mir else im
            raw = to565(im2)
            fn = os.path.join(OUT, name + mtag + ".bin")
            with open(fn, "wb") as f:
                f.write(raw)
            print("  -> %s%s.bin  %dx%d  %d bytes" % (name, mtag, tw, th, len(raw)))
    with open(os.path.join(OUT, "sizes.json"), "w") as f:
        json.dump(sizes, f)
    print("sizes.json:", sizes, "共 6 bin")


if __name__ == "__main__":
    main()
