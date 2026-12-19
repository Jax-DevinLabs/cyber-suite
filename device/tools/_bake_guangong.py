# -*- coding: utf-8 -*-
"""_bake_guangong.py —— 关公主题素材合成（复用太上老君方炉）。"""
import json, cv2
import numpy as np

D = r'D:/projeck_work/cyber-suite/device/firmware/themes/guangong'
fw, fh = 95, 190
bw, bh = 38, 34
mouth = 11
bud = open(D + '/buddha.bin', 'rb').read()
burn = open(D + '/burner.bin', 'rb').read()
FX, FY = (240 - fw) // 2, 2
BX, BY = (240 - bw) // 2, 240 - bh - 5

frame = bytearray(240 * 240 * 2)
for y in range(fh):
    sy = FY + y
    if not (0 <= sy < 240):
        continue
    for x in range(fw):
        sx = FX + x
        if not (0 <= sx < 240):
            continue
        i = (y * fw + x) * 2
        if bud[i] or bud[i + 1]:
            d = (sy * 240 + sx) * 2
            frame[d] = bud[i]; frame[d + 1] = bud[i + 1]
for y in range(bh):
    sy = BY + y
    if not (0 <= sy < 240):
        continue
    for x in range(bw):
        sx = BX + x
        if not (0 <= sx < 240):
            continue
        i = (y * bw + x) * 2
        if burn[i] or burn[i + 1]:
            d = (sy * 240 + sx) * 2
            frame[d] = burn[i]; frame[d + 1] = burn[i + 1]
open(D + '/static.bin', 'wb').write(frame)

a = np.frombuffer(bytes(frame), dtype='>u2').reshape(240, 240)
rgb = np.zeros((240, 240, 3), np.uint8)
rgb[:, :, 0] = ((a >> 11) & 31) * 255 // 31
rgb[:, :, 1] = ((a >> 5) & 63) * 255 // 63
rgb[:, :, 2] = (a & 31) * 255 // 31
solid = (rgb.sum(2) > 25)
mask = np.zeros((240, 240), np.uint8)
mask[:175] = solid[:175].astype(np.uint8) * 255
blur = cv2.GaussianBlur(mask, (0, 0), 5).astype(float) / 255.0
halo = np.clip(blur - mask.astype(float) / 255.0, 0, 1)
halo[:80] *= 1.3
halo = np.clip(halo, 0, 1)
glow = halo[..., None] * np.array([255, 215, 130], float)
solid_dil = cv2.dilate(solid.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
glow[solid_dil] = 0
glow[175:, :, :] = 0
g8 = glow.astype(np.uint8)
v = (((g8[:, :, 0].astype(np.uint16) & 0xF8) << 8) |
     ((g8[:, :, 1].astype(np.uint16) & 0xFC) << 3) |
     (g8[:, :, 2].astype(np.uint16) >> 3))
sp = bytearray()
vf = v.flatten()
for i in range(len(vf)):
    if vf[i]:
        sp.append(i & 0xFF)
        sp.append((i >> 8) & 0xFF)
        sp.append((vf[i] >> 8) & 0xFF)
        sp.append(vf[i] & 0xFF)
open(D + '/glow_sparse.bin', 'wb').write(sp)
json.dump({'buddha': [fw, fh], 'burner': [bw, bh], 'mouth_y': mouth,
           'FX': FX, 'FY': FY, 'BX': BX, 'BY': BY},
          open(D + '/sizes.json', 'w'))
print('static', len(frame), 'glow_sparse', len(sp), 'lit px', len(sp) // 4)
