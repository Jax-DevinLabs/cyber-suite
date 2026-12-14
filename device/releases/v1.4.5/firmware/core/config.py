# -*- coding: utf-8 -*-
# core/config.py —— 设备配置持久化
#
# 存什么：当前主题 id、各主题参数、设备 id、网络与通讯设置。
# 写盘策略：只在"配置真的变了"时写，且两次写之间至少间隔 5 秒（flash 寿命）。

try:
    import json
except ImportError:
    import ujson as json

PATH = "cfg.json"
_last_save = 0
_dirty = False
_cache = None


def load(path=None):
    global _cache
    p = path or PATH
    try:
        with open(p) as f:
            _cache = json.loads(f.read())
    except Exception:
        _cache = {}
    if not isinstance(_cache, dict):
        _cache = {}
    return _cache


def get(key, default=None):
    if _cache is None:
        load()
    return _cache.get(key, default)


def set(key, val, now=None):
    global _dirty
    if _cache is None:
        load()
    if _cache.get(key) != val:
        _cache[key] = val
        _dirty = True


def save(force=False, path=None, now_ms=None):
    """限频落盘：默认 5 秒内最多写一次。"""
    global _last_save, _dirty
    if not _dirty and not force:
        return False
    if now_ms is not None and not force:
        if now_ms - _last_save < 5000:
            return False
    p = path or PATH
    try:
        with open(p, "w") as f:
            f.write(json.dumps(_cache))
        _last_save = now_ms or 0
        _dirty = False
        return True
    except Exception:
        return False
