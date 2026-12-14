# -*- coding: utf-8 -*-
# core/themes.py —— 主题发现与加载（插件机制的实现）
#
# 一个主题 = 一个目录：
#   themes/<id>/theme.json   元数据 + 参数 schema + 动作/事件声明
#   themes/<id>/theme.py     class Theme，实现 5 个钩子
# 加主题 = 加目录，不改任何 core 代码。这就是"设备端不写死"。

import os
import sys

try:
    import json
except ImportError:
    import ujson as json


def _isdir(p):
    try:
        os.listdir(p)
        return True
    except OSError:
        return False


def find_root(base=""):
    """定位 themes 目录：先按固件所在目录找（电脑模拟），再按板子根目录找。"""
    cands = []
    if base:
        cands.append(base + "/themes")
    cands.append("themes")
    cands.append("firmware/themes")
    for p in cands:
        if _isdir(p):
            return p
    return "themes"


def read_meta(root, tid):
    try:
        with open(root + "/" + tid + "/theme.json") as f:
            return json.loads(f.read())
    except Exception:
        return None


def list_all(root):
    """返回所有合法主题的元数据列表（按 id 排序，保证启动确定）。"""
    out = []
    try:
        names = os.listdir(root)
    except OSError:
        return out
    for n in names:
        m = read_meta(root, n)
        # hidden 主题保留在固件（素材来源/开发中），但不出现在管理端切换列表
        if m and m.get("id") and not m.get("hidden"):
            out.append(m)
    out.sort(key=lambda x: x["id"])
    return out


def list_ids(root):
    return [m["id"] for m in list_all(root)]


def load(root, tid):
    """读取主题并执行其 theme.py，返回 (meta, ThemeClass)。"""
    meta = read_meta(root, tid)
    if not meta:
        raise ValueError("theme not found: " + str(tid))
    path = root + "/" + tid + "/theme.py"
    with open(path) as f:
        src = f.read()
    # 让主题能 import 自己目录里的模块（如 near_sprites.py）
    tdir = root + "/" + tid
    if tdir not in sys.path:
        sys.path.insert(0, tdir)
    ns = {"__name__": "theme_" + tid, "__file__": path}
    exec(src, ns)
    cls = ns.get("Theme")
    if cls is None:
        raise ValueError("theme.py 缺少 class Theme: " + tid)
    return meta, cls
