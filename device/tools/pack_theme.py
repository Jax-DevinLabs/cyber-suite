# -*- coding: utf-8 -*-
"""把主题目录打包成 .ctheme（zip），用于官网/H5 分发安装

用法：
  python device/tools/pack_theme.py --id winter
  python device/tools/pack_theme.py --all --out releases/themes
"""
import os
import sys
import json
import zipfile
import hashlib
import argparse

THEMES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "firmware", "themes")


def pack(tid, out_dir):
    d = os.path.normpath(os.path.join(THEMES, tid))
    meta_p = os.path.join(d, "theme.json")
    py_p = os.path.join(d, "theme.py")
    if not (os.path.isfile(meta_p) and os.path.isfile(py_p)):
        print("  [跳过] %s 缺 theme.json 或 theme.py" % tid)
        return None
    meta = json.load(open(meta_p, encoding="utf-8"))
    ver = meta.get("ver", "0.0.0")
    name = "%s-%s.ctheme" % (tid, ver)
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, name)

    files = ["theme.json", "theme.py"]
    gif = os.path.join(d, "preview.gif")
    if os.path.isfile(gif):
        files.append("preview.gif")

    # 校验和：覆盖能改变行为的两份文件
    h = hashlib.sha256()
    for f in ("theme.json", "theme.py"):
        h.update(open(os.path.join(d, f), "rb").read())
    checksum = h.hexdigest()

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(os.path.join(d, f), f)
        z.writestr("checksum.txt", checksum)

    print("  [打包] %s  (%.1f KB)" % (name, os.path.getsize(out) / 1024.0))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", default="", help="主题 id")
    ap.add_argument("--all", action="store_true", help="打包全部主题")
    ap.add_argument("--out", default="releases/themes", help="输出目录")
    a = ap.parse_args()

    if a.all:
        ids = sorted([n for n in os.listdir(THEMES)
                      if os.path.isdir(os.path.join(THEMES, n))])
    elif a.id:
        ids = [a.id]
    else:
        print("请给 --id <主题> 或 --all")
        sys.exit(1)

    done = 0
    for tid in ids:
        if pack(tid, a.out):
            done += 1
    print("完成 %d 个主题包 → %s" % (done, os.path.abspath(a.out)))


if __name__ == "__main__":
    main()
