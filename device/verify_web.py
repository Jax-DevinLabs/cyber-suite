# -*- coding: utf-8 -*-
"""verify_web.py —— 真机验证"网页实际发的那些请求"能不能通

为什么需要它：
  v1.4.4 里网页给每个请求都加了 ?_=时间戳 做缓存穿透，而板子是按
  path == "/api/themes" 精确匹配的 → 带 ? 就 404、body 为空 →
  页面 fetch 拿不到 JSON → 永远"连接中…"。
  我用 curl 验证时没带那个查询串，所以一直"验证通过"却实际是坏的。
  这个脚本专门按页面 JS 里的真实 URL 去打，并且会把页面里出现的
  所有 /api/... 字面量都试一遍，防止再犯。

用法： <装 mpremote 的 python> device/verify_web.py [IP]
"""
import json
import re
import sys
import time
import urllib.request

IP = sys.argv[1] if len(sys.argv) > 1 else "192.168.31.248"
BASE = "http://" + IP
FAIL = []


def req(path, method="GET", timeout=6):
    ts = int(time.time() * 1000)
    sep = "&" if "?" in path else "?"
    url = BASE + path + (sep + "_=%d" % ts)     # 和网页一样带缓存穿透
    r = urllib.request.Request(url, method=method,
                              data=b"" if method == "POST" else None)
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return resp.status, resp.read(), dict(resp.headers)


def check(name, cond, detail=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + ("  " + detail if detail else ""))
    if not cond:
        FAIL.append(name)


def get_json(path):
    st, body, hdr = req(path)
    return st, json.loads(body.decode()), body, hdr


def main():
    print("板子：%s\n" % BASE)

    # ---------- 1. 页面 ----------
    st, body, hdr = req("/")
    txt = body.decode("utf-8", "replace")
    check("首页 200", st == 200, "status=%d" % st)
    check("首页正文是 HTML（不带裸响应头）", txt.startswith("<!DOCTYPE html>"))
    cl = hdr.get("Content-Length") or hdr.get("content-length")
    check("首页有 Content-Length 且与实际一致", cl is not None and int(cl) == len(body),
          "CL=%s 实际=%d" % (cl, len(body)))

    # ---------- 2. 从页面里挖出所有 /api/... 端点，逐个验证 ----------
    # 从页面里挖出所有 /api/... 端点（网页里写成 '/api/state?_='+Date.now()
    # 这种拼接形式，所以先按 ? 截断再取，别整条丢掉）
    raw = re.findall(r"'(/api/[A-Za-z0-9_/?=&]*)'", txt)
    paths = sorted(set(p.split("?")[0] for p in raw))
    print("\n页面里出现的接口：%s" % ", ".join(paths))
    for p in paths:
        try:
            st, body, hdr = req(p, "POST" if p in ("/api/feed", "/api/reset", "/api/snap") else "GET")
            ok = st == 200 and len(body) > 0
            check("页面用的 %s 能通" % p, ok, "status=%d len=%d" % (st, len(body)))
        except Exception as e:
            check("页面用的 %s 能通" % p, False, repr(e))

    # ---------- 3. 主题列表 / 状态 ----------
    st, d, body, hdr = get_json("/api/themes")
    check("themes 是合法 JSON", st == 200 and isinstance(d.get("themes"), list),
          "n=%d" % len(d.get("themes") or []))
    check("themes 带 seq/boot", isinstance(d.get("seq"), int) and isinstance(d.get("boot"), int),
          "seq=%s boot=%s" % (d.get("seq"), d.get("boot")))
    check("每个主题都有 actions", all(isinstance(t.get("actions"), list) for t in d["themes"]))
    cur0 = d["cur"]

    st, s, _, _ = get_json("/api/state")
    check("state 是合法 JSON", st == 200 and "rssi" in s, json.dumps(s))

    # ---------- 4. 切主题：写请求带权威状态，立刻读得到 ----------
    targets = [x["id"] for x in d["themes"] if x["id"] != cur0]
    if targets:
        t = targets[0]
        st, sw, _, _ = get_json("/api/theme?id=" + t)
        check("POST 切到 %s 回带 cur+seq" % t, sw.get("cur") == t and isinstance(sw.get("seq"), int),
              json.dumps(sw))
        st, d2, _, _ = get_json("/api/themes")
        check("立刻读就是 %s" % t, d2["cur"] == t and d2["seq"] == sw["seq"],
              "cur=%s seq=%s" % (d2["cur"], d2["seq"]))
        time.sleep(2.0)
        st, d3, _, _ = get_json("/api/themes")
        check("2 秒后仍是 %s（没自己变回去）" % t, d3["cur"] == t, "cur=%s" % d3["cur"])

        # ---------- 5. 连点 ----------
        seq = [targets[i % len(targets)] for i in range(3)]
        for x in seq:
            req("/api/theme?id=" + x, "POST")
        st, d4, _, _ = get_json("/api/themes")
        check("连点 3 次停在最后一个(%s)" % seq[-1], d4["cur"] == seq[-1], "cur=%s" % d4["cur"])

        # ---------- 6. 操作按钮那条 URL（带 k= 和缓存穿透） ----------
        acts = []
        for x in d["themes"]:
            if x["id"] == d4["cur"]:
                acts = x["actions"]
        if acts:
            u = acts[0]["url"]
            ts = int(time.time() * 1000)
            r = urllib.request.Request(BASE + u + "&_=%d" % ts, method="POST", data=b"")
            with urllib.request.urlopen(r, timeout=6) as resp:
                ok = resp.status == 200 and len(resp.read()) > 0
            check("操作按钮 %s 能通" % u, ok)

    # ---------- 7. 诊断 ----------
    st, g, _, _ = get_json("/api/diag")
    check("diag 可读", st == 200 and "acc" in g, json.dumps(g))
    if g.get("err"):
        print("        注意：板子端有 %d 次处理异常" % g["err"])
    if g.get("empty"):
        print("        注意：有 %d 条连接连上但没发请求（浏览器预连接）" % g["empty"])

    print("\n%s" % ("全部通过" if not FAIL else "失败 %d 项：%s" % (len(FAIL), FAIL)))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
