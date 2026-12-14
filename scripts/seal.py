# -*- coding: utf-8 -*-
"""seal.py —— 封版：把当前 device/firmware 快照存进 device/releases/vX.Y.Z/

用法（在 cyber-suite 根目录）：
    python scripts/seal.py            # 用 device/VERSION 的号封版
    python scripts/seal.py 1.1.0      # 指定新版本号（同时写回 VERSION）
    python scripts/seal.py 1.1.0 --minor   # 自动把次版本 +1（1.0.0 → 1.1.0）
    python scripts/seal.py 1.0.1 --patch   # 自动把修订号 +1

做了什么：
    1. 读/写 device/VERSION
    2. 复制 device/firmware/ → device/releases/v<版本>/firmware/
    3. 在 releases 里写 RELEASE.md（时间、版本、文件数、大小）
    4. git tag v<版本>（有 git 才做）
    5. 不覆盖已存在的同名版本目录（防手滑），--force 可覆盖

烧录规则：永远从 device/firmware/ 推到板子；回滚就把 releases/vX/firmware 覆盖回去。
"""
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEV = os.path.join(ROOT, "device")
FW = os.path.join(DEV, "firmware")
VER_FILE = os.path.join(DEV, "VERSION")
REL = os.path.join(DEV, "releases")

SKIP_DIRS = {"__pycache__", ".git"}
SKIP_EXT = {".pyc", ".log"}


def read_ver():
    try:
        with open(VER_FILE) as f:
            return f.read().strip()
    except OSError:
        return ""


def write_ver(v):
    with open(VER_FILE, "w") as f:
        f.write(v + "\n")


def bump(v, part):
    try:
        a, b, c = (v.split(".") + ["0", "0"])[:3]
        a, b, c = int(a), int(b), int(c)
    except ValueError:
        a, b, c = 1, 0, 0
    if part == "minor":
        b += 1
        c = 0
    else:
        c += 1
    return "%d.%d.%d" % (a, b, c)


def copy_tree(src, dst):
    n = 0
    total = 0
    for base, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        rel = os.path.relpath(base, src)
        out = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(out, exist_ok=True)
        for fn in files:
            if os.path.splitext(fn)[1] in SKIP_EXT:
                continue
            sp = os.path.join(base, fn)
            dp = os.path.join(out, fn)
            shutil.copy2(sp, dp)
            n += 1
            total += os.path.getsize(sp)
    return n, total


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = [a for a in sys.argv[1:] if a.startswith("--")]
    force = "--force" in flags

    cur = read_ver()
    if args:
        v = args[0]
    elif "--minor" in flags:
        v = bump(cur, "minor")
    elif "--patch" in flags:
        v = bump(cur, "patch")
    else:
        v = cur

    if not v:
        print("device/VERSION 为空，请给版本号：python scripts/seal.py 1.0.0")
        return 1
    if not os.path.isdir(FW):
        print("找不到 device/firmware/，检查目录")
        return 1

    dst = os.path.join(REL, "v" + v)
    if os.path.exists(dst) and not force:
        print("版本目录已存在：%s（要覆盖加 --force）" % dst)
        return 1

    if os.path.exists(dst):
        shutil.rmtree(dst)
    os.makedirs(dst, exist_ok=True)

    fw_dst = os.path.join(dst, "firmware")
    n, total = copy_tree(FW, fw_dst)
    write_ver(v)

    with open(os.path.join(dst, "RELEASE.md"), "w", encoding="utf-8") as f:
        f.write("# v%s\n\n" % v)
        f.write("- 封版时间：%s\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
        f.write("- 文件数：%d\n" % n)
        f.write("- 大小：%.1f KB\n" % (total / 1024.0))
        f.write("- 来源：device/firmware/\n")
        f.write("\n回滚：把本目录 firmware/ 覆盖回 device/firmware/ 后重新烧录。\n")

    print("封版完成 v%s" % v)
    print("  快照：%s（%d 个文件，%.1f KB）" % (dst, n, total / 1024.0))
    print("  版本号已写入 device/VERSION")

    try:
        import subprocess
        subprocess.run(["git", "-C", ROOT, "tag", "-f", "v" + v],
                       check=False, capture_output=True)
        print("  git tag v%s 已打" % v)
    except Exception:
        pass

    print("\n烧录：把 device/firmware/ 全部内容推到板子根目录")
    return 0


if __name__ == "__main__":
    sys.exit(main())
