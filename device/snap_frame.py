import subprocess, sys, os, serial, time

COM = "COM5"
PY = sys.executable
ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "..", "out")
os.makedirs(OUT, exist_ok=True)

s = serial.Serial(COM, 115200, timeout=0.5)
s.write(b'\x03\x03'); time.sleep(1.2); s.read(8192)
code = b"import snap_onboard\r\n"
s.write(b'\x05'); time.sleep(0.4)
s.write(code); s.write(b'\x04')
t0 = time.time(); out = b""
while time.time() - t0 < 10:
    out += s.read(8192)
    if b'SNAP_OK' in out or b'NO_SNAPSHOT' in out or b'ERR' in out:
        break
txt = out.decode(errors="replace")
print(txt[-200:])
s.close()
if b'SNAP_OK' not in out:
    print("no snapshot on board")
    sys.exit(1)

r = subprocess.run([PY, "-m", "mpremote", "connect", COM, "fs", "cp",
                    ":/frame_snap.bin", os.path.join(OUT, "frame_snap.bin")],
                   capture_output=True, text=True)

from PIL import Image
data = open(os.path.join(OUT, "frame_snap.bin"), "rb").read()
rgb = bytearray(240 * 240 * 3)
for k in range(0, min(len(data), 240*240*2), 2):
    v = (data[k] << 8) | data[k+1]
    j = (k // 2) * 3
    rgb[j] = ((v >> 11) & 0x1F) * 255 // 31
    rgb[j+1] = ((v >> 5) & 0x3F) * 255 // 63
    rgb[j+2] = (v & 0x1F) * 255 // 31
Image.frombytes("RGB", (240, 240), bytes(rgb)).save(os.path.join(OUT, "frame_snap.png"))
print("saved: out/frame_snap.png")
