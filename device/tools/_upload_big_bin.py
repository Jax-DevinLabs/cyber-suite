# -*- coding: utf-8 -*-
"""_upload_big_bin.py —— 通过REPL分块写大bin到板子（绕过fs cp截断）。临时脚本。"""
import base64, subprocess, sys
BIN = "firmware/themes/bikini/bikini_sprites.bin"
DEST = "themes/bikini/bikini_sprites.bin"
data = open(BIN, "rb").read()
print("total", len(data))
CHUNK = 8192   # 8KB/块，base64后11KB，串口安全

def run(code, timeout=60):
    r = subprocess.run([sys.executable, "-m", "mpremote", "connect", "COM5", "exec", code],
                       capture_output=True, text=True, timeout=timeout)
    if r.returncode: print("ERR", r.stderr[-200:]); sys.exit(1)
    return r.stdout

# 初始化
run("open('%s','wb').close()" % DEST)
for i in range(0, len(data), CHUNK):
    b = base64.b64encode(data[i:i+CHUNK]).decode()
    run("import ubinascii; f=open('%s','ab'); f.write(ubinascii.a2b_base64('%s')); f.close()" % (DEST, b))
    if (i//CHUNK) % 20 == 0: print("  %d/%d" % (i, len(data)))
# 核对
out = run("import os; print(os.stat('%s')[6])" % DEST)
sz = int(out.strip().splitlines()[-1])
print("board size:", sz, "expected:", len(data), "OK" if sz == len(data) else "MISMATCH")
