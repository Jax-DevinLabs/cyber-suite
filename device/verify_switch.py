# -*- coding: utf-8 -*-
"""verify_switch.py —— 真机验证"管理页切主题"协议（老板反复报的那条）

测什么：
  1. POST /api/theme?id=X 之后，立刻 GET /api/themes 就必须返回 X
     （板子端原来要等主循环加载完才更新 cur → 网页拿到旧值 → 高亮跳回）
  2. 等 2.5 秒再查，仍然是 X（不能自己变回去）
  3. 连发 3 个切主题，最终必须停在最后一个（板子端原来只认第一条，后面全丢）
  4. 3 秒后仍然是最后一个
  5. 板子发出的网页里必须含新逻辑标记（want/wantTs/loadThemes 轮询）

用法： python device/verify_switch.py [IP]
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
    r = urllib.request.Request(BASE + path, method=method,
                               data=b"" if method == "POST" else None)
    t0 = time.time()
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", "replace")
    return body, (time.time() - t0) * 1000.0


def cur(timeout=6):
    body, ms = req("/api/themes?_=%d" % time.time_ns(), timeout=timeout)
    return json.loads(body)["cur"], ms


def check(name, cond, detail=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + ("  " + detail if detail else ""))
    if not cond:
        FAIL.append(name)


def main():
    print("板子：%s" % BASE)
    c0, ms = cur()
    print("当前主题：%s（/api/themes %.0fms）" % (c0, ms))

    body, _ = req("/")
    check("网页含新逻辑(want)", "wantTs" in body)
    check("网页轮询里会重新拉主题列表", "loadThemes();   // " in body or "ticks%2==0" in body)

    targets = ["halloween", "winter", "fireworks", "neon"]
    for t in targets:
        if t == c0:
            continue
        req("/api/theme?id=" + t, "POST")
        now, _ = cur()                      # 紧接着查，不给板子加载时间
        check("POST %s 后立即查就是 %s" % (t, t), now == t, "实际=%s" % now)
        time.sleep(2.5)
        late, _ = cur()
        check("%s 等 2.5s 没自己变" % t, late == t, "实际=%s" % late)

    # 连发三个（模拟连点）：最终必须停最后一个
    seq = ["winter", "halloween", "neon"]
    for t in seq:
        req("/api/theme?id=" + t, "POST")
    c1, _ = cur()
    check("连点 3 次停在最后一个(neon)", c1 == "neon", "实际=%s" % c1)
    time.sleep(3.0)
    c2, _ = cur()
    check("连点后 3s 仍停在 neon", c2 == "neon", "实际=%s" % c2)

    print("\n%s" % ("全部通过" if not FAIL else "失败 %d 项：%s" % (len(FAIL), FAIL)))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
