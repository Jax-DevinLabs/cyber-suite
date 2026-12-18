# -*- coding: utf-8 -*-
"""_grab_frame.py —— 从板子 /api/frame 拉一帧存 PNG。临时脚本。
用法: python tools/_grab_frame.py [输出.png] [帧数N(间隔0.5s)]"""
import socket, sys, time
import numpy as np
import cv2

IP = "192.168.31.248"
W = H = 240


def req(path, timeout=6.0, max_recv=400000):
    s = socket.create_connection((IP, 80), timeout=timeout)
    s.sendall(("GET %s HTTP/1.0\r\nHost: %s\r\n\r\n" % (path, IP)).encode())
    buf = b""
    while len(buf) < max_recv:
        d = s.recv(65536)
        if not d:
            break
        buf += d
    s.close()
    head, _, body = buf.partition(b"\r\n\r\n")
    return head.decode(errors="replace"), body


def to_png(body, path):
    a = np.frombuffer(body[:W * H * 2], dtype=">u2").reshape(H, W)
    r = (((a >> 11) & 0x1F) * 255 // 31).astype(np.uint8)
    g = (((a >> 5) & 0x3F) * 255 // 63).astype(np.uint8)
    b = ((a & 0x1F) * 255 // 31).astype(np.uint8)
    img = np.dstack([b, g, r])  # cv2 BGR
    ok, buf2 = cv2.imencode(".png", img)
    assert ok
    buf2.tofile(path)
    print("saved", path)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "_frame.png"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    for i in range(n):
        head, body = req("/api/frame")
        p = out if n == 1 else out.replace(".png", "_%d.png" % i)
        to_png(body, p)
        if i < n - 1:
            time.sleep(0.5)
