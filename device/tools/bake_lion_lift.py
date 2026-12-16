# -*- coding: utf-8 -*-
"""烘焙舞狮「整只翘起」帧序列 —— 刚体旋转版（大小不变，不是剪切压扁）
源：device/docs/ref/sprites_cny/lion_a/b/c.png（头左尾右）
做法：以尾部脚底为支点把整只狮子旋转 ANGLES 度（头昂起），再整体上抬 LIFTS px。
      整只狮子刚体变换 → 尺寸完全不变；黑=透明。
输出：device/firmware/themes/fireworks/lion_{a,b,c}_lift{1,2,3}.bin
"""
import os
from PIL import Image

SRC = 'device/docs/ref/sprites_cny'
DST = 'device/firmware/themes/fireworks'
W, H = 111, 96
# 支点：狮尾脚底（贴地处）——旋转时后脚钉住、头昂起
PIVOT = (58, 52)  # 支点在狮身中心：头昂起、尾略沉，整只不裁切
# 三档：旋转角(度) + 整只上抬(px)
STAGES = ((-8, 1), (-14, 3), (-20, 5))  # 负角度=头昂起；整只微抬


def bake(name, angle, lift, tag):
    im = Image.open(os.path.join(SRC, name + '.png')).convert('RGB')
    if im.size != (W, H):
        im = im.resize((W, H), Image.LANCZOS)
    # 刚体旋转：正角度=头(左)昂起；BICUBIC 平滑；expand=False 保持画布 111×96
    rot = im.rotate(angle, resample=Image.BICUBIC, expand=False,
                    center=PIVOT, fillcolor=(0, 0, 0))
    # 整只上抬 lift px（不缩放）
    out = Image.new('RGB', (W, H), (0, 0, 0))
    out.paste(rot.crop((0, lift, W, H)), (0, 0))
    raw = bytearray()
    for (r, g, b) in out.getdata():
        v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
        raw += bytes([v >> 8, v & 0xFF])
    path = os.path.join(DST, '%s_lift%d.bin' % (name, tag))
    open(path, 'wb').write(raw)
    return path


for name in ('lion_a', 'lion_b', 'lion_c'):
    for i, (angle, lift) in enumerate(STAGES, 1):
        p = bake(name, angle, lift, i)
        print('baked', os.path.basename(p), 'angle', angle, 'lift', lift)
