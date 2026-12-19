# -*- coding: utf-8 -*-
"""_recompose_shrine.py —— 重新合成佛龛/道士的 static.bin + halo_frames.bin（香炉下移后）。"""
import json, os, cv2
from PIL import Image
import numpy as np, math

BASE = r'D:/projeck_work/cyber-suite/device/firmware/themes'
CFG = {
    'dunhuang_shrine': dict(BX=96, BY=198),
    'taoist': dict(BX=96, BY=189),
}


def compose(theme, bx, by):
    D = os.path.join(BASE, theme)
    meta = json.load(open(D + '/sizes.json'))
    fw, fh = meta['buddha']; bw, bh = meta['burner']
    bud = open(D + '/buddha.bin', 'rb').read(); burn = open(D + '/burner.bin', 'rb').read()
    fx, fy = (240 - fw) // 2, 2
    frame = bytearray(240 * 240 * 2)
    for y in range(fh):
        sy = fy + y
        if not (0 <= sy < 240): continue
        for x in range(fw):
            sx = fx + x
            if not (0 <= sx < 240): continue
            i = (y * fw + x) * 2
            if bud[i] or bud[i + 1]:
                d = (sy * 240 + sx) * 2; frame[d] = bud[i]; frame[d + 1] = bud[i + 1]
    for y in range(bh):
        sy = by + y
        if not (0 <= sy < 240): continue
        for x in range(bw):
            sx = bx + x
            if not (0 <= sx < 240): continue
            i = (y * bw + x) * 2
            if burn[i] or burn[i + 1]:
                d = (sy * 240 + sx) * 2; frame[d] = burn[i]; frame[d + 1] = burn[i + 1]
    open(D + '/static.bin', 'wb').write(frame)
    a = np.frombuffer(bytes(frame), dtype='>u2').reshape(240, 240)
    rgb = np.zeros((240, 240, 3), np.uint8)
    rgb[:, :, 0] = ((a >> 11) & 31) * 255 // 31
    rgb[:, :, 1] = ((a >> 5) & 63) * 255 // 63
    rgb[:, :, 2] = (a & 31) * 255 // 31
    mask = (rgb.sum(2) > 25).astype(np.uint8) * 255
    N = 8; frames = bytearray()
    for k in range(N):
        ph = k * 2 * math.pi / N; s = 0.45 + 0.20 * (0.5 + 0.5 * math.sin(ph))
        blur = cv2.GaussianBlur(mask, (0, 0), 5).astype(float) / 255.0
        halo = np.clip(blur - mask.astype(float) / 255.0, 0, 1)
        w = halo.copy(); w[:80] *= 1.3
        g = w[..., None] * np.array([255, 215, 130]) * s
        o = np.minimum(255, rgb.astype(float) + g * (rgb.sum(2) < 30)[..., None]).astype(np.uint8)
        r, gg, b = o[:, :, 0], o[:, :, 1], o[:, :, 2]
        v = (((r.astype(np.uint16) & 0xF8) << 8) | ((gg.astype(np.uint16) & 0xFC) << 3) | (b.astype(np.uint16) >> 3))
        frames.extend(v.astype('>u2').tobytes())
    open(D + '/halo_frames.bin', 'wb').write(frames)
    meta.update({'FX': fx, 'FY': fy, 'BX': bx, 'BY': by})
    json.dump(meta, open(D + '/sizes.json', 'w'))
    print(theme, 'recomposed:', len(frame), len(frames))


for t, c in CFG.items():
    compose(t, c['BX'], c['BY'])
