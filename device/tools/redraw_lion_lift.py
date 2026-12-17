# -*- coding: utf-8 -*-
"""手工重绘「托举站立」精灵 —— 刚体整只旋转（全身线条统一变换，不逐列渐变）
母版：device/docs/ref/sprites_cny/lion_a.png（唯一身份/风格来源）
修正：上一版逐列角度渐变 warp 把狮头拉长、线条扭曲（老板指出）；
      改为整只统一角度刚体旋转 → 所有线条一起转、比例不变、自然。
姿态：头昂起、整只上扬（南狮「上腿」侧面剪影），后脚贴近基线。
输出：lion_{a,b,c}_lift{1,2,3}.bin（111×150 RGB565 大端，黑=透明）
"""
import os
from PIL import Image

SRC = 'device/docs/ref/sprites_cny'
DST = 'device/firmware/themes/fireworks'
W, H0 = 111, 96
CH = 150
CY = CH - H0            # 原图贴画布底部（脚底对齐）
PIVOT = (60, CY + 55)   # 刚体旋转中心：身体中后部
# 三档：(旋转角, 负=头昂起 / 整只上抬px)
STAGES = ((-9, 3), (-15, 6), (-22, 9))


def bake(name, angle, up, tag):
    im = Image.open(os.path.join(SRC, name + '.png')).convert('RGBA')
    if im.size != (W, H0):
        im = im.resize((W, H0), Image.LANCZOS)
    big = Image.new('RGBA', (W, CH), (0, 0, 0, 0))
    big.paste(im, (0, CY))
    rot = big.rotate(angle, resample=Image.BICUBIC, expand=False,
                     center=PIVOT, fillcolor=(0, 0, 0, 0))
    out = Image.new('RGBA', (W, CH), (0, 0, 0, 0))
    out.paste(rot.crop((0, up, W, CH)), (0, 0))
    raw = bytearray()
    for (r, g, b, _a) in out.getdata():
        v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
        raw += bytes([v >> 8, v & 0xFF])
    p = os.path.join(DST, '%s_lift%d.bin' % (name, tag))
    open(p, 'wb').write(raw)
    return out.convert('RGB')


if __name__ == '__main__':
    imgs = []
    for name in ('lion_a', 'lion_b', 'lion_c'):
        for i, (ang, up) in enumerate(STAGES, 1):
            img = bake(name, ang, up, i)
            print('baked', name, i, ang, up)
            if name == 'lion_a':
                imgs.append(img)
    sheet = Image.new('RGB', (222 * 3, 300), (10, 10, 10))
    for i, img in enumerate(imgs):
        sheet.paste(img.resize((222, 300)), (i * 222, 0))
    sheet.save('out/artist/rigid_lift_3stages.png')
    print('sheet saved')
