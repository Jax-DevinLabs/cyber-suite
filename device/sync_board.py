# -*- coding: utf-8 -*-
"""sync_board.py —— 只同步 Python/主题文件到板子（不重刷固件、不动 cfg.json）

为什么单独写一个：
  flash_all.py 会重刷 SPIRAM 固件（要按 BOOT），还会把 firmware/cfg.json
  覆盖到板子 —— 那份是模板，没有 wifi 账号密码，覆盖上去板子就断网、
  管理页直接打不开。而且它的主题列表是手写的，漏了 halloween。
  改代码/改主题只需要走这里：遍历 firmware/ 逐个 fs cp，跳过 cfg.json。

用法（任意装了 mpremote 的 python）：
    python device/sync_board.py            # 默认 COM5
    python device/sync_board.py --com COM4
    python device/sync_board.py --dry      # 只打印要传什么
"""
import argparse
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
FW = os.path.join(ROOT, "firmware")
SKIP_NAMES = {"cfg.json", "bake.py"}      # cfg.json = 板子的 wifi/参数，绝不能覆盖
SKIP_EXT = {".pyc", ".log", ".png", ".gif", ".mp4", ".bat"}
SKIP_DIRS = {"__pycache__", "backup", "releases", "aquarium"}
# aquarium 是隐藏主题（351ms/帧，只当素材库），bin 也很大，不同步
# .bin 精灵默认不动（这轮没改烘焙产物），要一起传加 --with-bin
KEEP_EXT = {".py", ".json"}


def collect(with_bin=False):
    """返回 [(本地路径, 板子目标)]，目录用目标路径 + '/' 结尾表示。"""
    exts = set(KEEP_EXT)
    if with_bin:
        exts.add(".bin")
    items = []
    for dirpath, dirnames, filenames in os.walk(FW):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        rel = os.path.relpath(dirpath, FW).replace("\\", "/")
        if rel != ".":
            items.append(("/mkdir#", ":" + rel + "/"))
        for fn in sorted(filenames):
            if fn in SKIP_NAMES:
                continue
            if os.path.splitext(fn)[1].lower() not in exts:
                continue
            if os.path.splitext(fn)[1].lower() in SKIP_EXT:
                continue
            src = os.path.join(dirpath, fn)
            dst = ":" + (fn if rel == "." else rel + "/" + fn)
            items.append((src, dst))
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--com", default="COM5")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--no-reset", action="store_true")
    ap.add_argument("--with-bin", action="store_true", help="连精灵 .bin 一起传（很慢）")
    a = ap.parse_args()

    items = collect(a.with_bin)
    print("准备同步 %d 项 → %s" % (len(items), a.com))
    if a.dry:
        for src, dst in items:
            print("   ", src, "->", dst)
        return

    fail = []
    # 注意：mpremote 的 fs cp 一次只能传一个文件（多写几个会被当成"多源→目录"）。
    # 所以还是逐个传；一次 connect 大约 1.5s + 传文件，31 个文件约 2 分钟。
    for src, dst in items:
        if src == "/mkdir#":
            try:
                subprocess.run([sys.executable, "-m", "mpremote", "connect", a.com,
                                "fs", "mkdir", dst], capture_output=True, text=True,
                               errors="replace", timeout=60)
            except Exception:
                pass
            continue
        try:
            r = subprocess.run([sys.executable, "-m", "mpremote", "connect", a.com,
                                "fs", "cp", src, dst], capture_output=True, text=True,
                               errors="replace", timeout=60)
        except subprocess.TimeoutExpired:
            print("FAIL " + dst + "  (timeout)")
            fail.append((dst, "timeout"))
            continue
        out = (r.stdout or "") + (r.stderr or "")
        ok = (r.returncode == 0) and (("cp " + src) in out or src in out or "Up to date" in out)
        print(("OK   " if ok else "FAIL ") + dst)
        if not ok:
            fail.append((dst, out.strip()[-120:]))

    if fail:
        print("\n%d 项失败：" % len(fail))
        for dst, msg in fail:
            print("  ", dst, msg)
        sys.exit(1)
    print("\n全部传完")

    if not a.no_reset:
        time.sleep(1)
        # 用 soft-reset（Ctrl-D 软重启）而不是 exec machine.reset()：
        # 后者在板子重启后等不到回应，会把整个脚本吊死
        try:
            subprocess.run([sys.executable, "-m", "mpremote", "connect", a.com,
                            "soft-reset"], capture_output=True, text=True,
                           errors="replace", timeout=60)
            print("已软复位，板子启动新代码")
        except Exception as e:
            print("软复位命令没返回（板子一般已经重启）:", repr(e)[:80])


if __name__ == "__main__":
    main()
