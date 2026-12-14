# -*- coding: utf-8 -*-
"""主题包体检：schema / 红线 / 体积

用法（仓库根目录）：
  python scripts/validate_themes.py
  python scripts/validate_themes.py --root device/firmware/themes
"""
import os
import sys
import json
import argparse

ALLOWED_TYPES = ("int", "bool", "enum", "color")
BANNED = ("import machine", "import network", "import socket", "open(")
MAX_PY = 32 * 1024
MAX_GIF = 500 * 1024


def check(root):
    errs = []
    warns = []
    if not os.path.isdir(root):
        return ["主题根目录不存在: " + root], warns, 0

    ids = []
    for tid in sorted(os.listdir(root)):
        d = os.path.join(root, tid)
        if not os.path.isdir(d):
            continue
        py = os.path.join(d, "theme.py")
        js = os.path.join(d, "theme.json")
        if not os.path.isfile(py) or not os.path.isfile(js):
            errs.append("%s: 缺少 theme.py 或 theme.json" % tid)
            continue

        # ---- theme.json ----
        try:
            meta = json.load(open(js, encoding="utf-8"))
        except Exception as e:
            errs.append("%s: theme.json 解析失败 %s" % (tid, e))
            continue
        if meta.get("id") != tid:
            errs.append("%s: 目录名与 theme.json 的 id(%s) 不一致" % (tid, meta.get("id")))
        for fld in ("name", "ver", "desc"):
            if not meta.get(fld):
                errs.append("%s: theme.json 缺少字段 %s" % (tid, fld))
        for spec in meta.get("params") or []:
            k = spec.get("k")
            t = spec.get("type")
            if not k:
                errs.append("%s: params 缺少 k" % tid)
            if t not in ALLOWED_TYPES:
                errs.append("%s: 参数 %s 的 type=%r 不合法" % (tid, k, t))
            if t == "int":
                for fld in ("min", "max", "def"):
                    if spec.get(fld) is None:
                        errs.append("%s: int 参数 %s 缺少 %s" % (tid, k, fld))
                if spec.get("min") is not None and spec.get("max") is not None:
                    if spec["min"] >= spec["max"]:
                        errs.append("%s: 参数 %s 的 min>=max" % (tid, k))
            if t == "enum" and not spec.get("options"):
                errs.append("%s: enum 参数 %s 缺少 options" % (tid, k))
        for act in meta.get("actions") or []:
            if not act.get("k") or not act.get("label"):
                errs.append("%s: action 缺少 k 或 label" % tid)

        # ---- theme.py ----
        src = open(py, encoding="utf-8").read()
        size = len(src.encode("utf-8"))
        if size > MAX_PY:
            errs.append("%s: theme.py %.0f KB 超过 32 KB 上限" % (tid, size / 1024.0))
        for bad in BANNED:
            if bad in src:
                errs.append("%s: theme.py 出现违禁写法 %r（主题不许碰硬件/网络/文件）" % (tid, bad))
        if "class Theme" not in src:
            errs.append("%s: theme.py 缺少 class Theme" % tid)
        for hook in ("def setup", "def update", "def draw", "def command"):
            if hook not in src:
                errs.append("%s: theme.py 缺少 %s" % (tid, hook))
        if "state" not in src:
            warns.append("%s: 未实现 state()（H5 拿不到状态，非致命）" % tid)

        # ---- gif ----
        gif = os.path.join(d, "preview.gif")
        if os.path.isfile(gif):
            sz = os.path.getsize(gif)
            if sz > MAX_GIF:
                warns.append("%s: preview.gif %.0f KB，官网首屏会慢（建议 ≤500KB）" % (tid, sz / 1024.0))
        else:
            warns.append("%s: 没有 preview.gif（官网格子会空着）" % tid)

        ids.append(tid)

    if not ids:
        errs.append("一个主题都没找到（检查目录层级）")
    return errs, warns, len(ids)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.join("device", "firmware", "themes"))
    a = ap.parse_args()
    errs, warns, n = check(a.root)

    print("主题目录: %s" % os.path.abspath(a.root))
    print("发现主题: %d 个 -> %s" % (n, ", ".join(sorted(os.listdir(a.root)))))
    for w in warns:
        print("  [警告] " + w)
    for e in errs:
        print("  [错误] " + e)
    if errs:
        print("\n结论: 不通过（%d 个错误）" % len(errs))
        sys.exit(1)
    print("\n结论: 全部通过")


if __name__ == "__main__":
    main()
