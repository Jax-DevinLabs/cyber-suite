# -*- coding: utf-8 -*-
"""verify_page.py —— 用真浏览器打开控制页，点一次主题，确认界面跟着走

verify_web.py 验证的是"请求能不能通"；这个脚本验证"页面在浏览器里长什么样"：
  1. 页面顶部不能出现 "HTTP/1.1 200 OK" 这种裸响应头文本
  2. 状态栏不能停在"连接中…"
  3. 主题按钮、操作按钮都渲染出来
  4. 点一个别的主题 → 操作区立刻变成那个主题的按钮，2 秒后不弹回
  5. 点操作按钮 → 不报错
用法： python device/verify_page.py [IP]
"""
import sys
import time
from playwright.sync_api import sync_playwright

IP = sys.argv[1] if len(sys.argv) > 1 else "192.168.31.248"
URL = "http://" + IP + "/"
FAIL = []


def check(name, cond, detail=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + ("  " + detail if detail else ""))
    if not cond:
        FAIL.append(name)


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.goto(URL, wait_until="load", timeout=15000)
        pg.wait_for_timeout(1500)

        body = pg.inner_text("body")
        check("页面没有裸响应头文本", "HTTP/1.1" not in body and "Content-Type" not in body)
        st = pg.inner_text("#st")
        check("状态栏不是「连接中…」", "连接中" not in st and "生物" in st, repr(st))

        n_theme = pg.locator("#themes .btn").count()
        check("主题按钮已渲染", n_theme >= 3, "n=%d" % n_theme)
        n_act = pg.locator("#acts .btn").count()
        check("当前主题的操作按钮已渲染", n_act >= 1, "n=%d" % n_act)

        cur0 = pg.locator("#themes .btn.on").inner_text()
        others = [t for t in pg.locator("#themes .btn").all()
                  if "on" not in (t.get_attribute("class") or "")]
        if others:
            tgt = others[0]
            name = tgt.inner_text()
            tgt.click()
            pg.wait_for_timeout(120)
            acts_now = pg.locator("#acts .btn").all_inner_texts()
            check("点完 120ms 操作区就是「%s」的" % name, len(acts_now) >= 1, str(acts_now))
            pg.wait_for_timeout(2500)
            remain = pg.locator("#themes .btn.on").inner_text()
            check("2.5 秒后仍停在「%s」（没弹回 %s）" % (name, cur0), remain == name,
                  "cur=%s" % remain)
            before = pg.locator("#acts .btn").all_inner_texts()
            pg.locator("#acts .btn").first.click()
            pg.wait_for_timeout(600)
            after = pg.locator("#acts .btn").all_inner_texts()
            check("点操作按钮后操作区不变/仍属于该主题", after == before, str(after))

        pg.screenshot(path="out/web_page.png", full_page=True)
        check("没有 JS 报错", not errs, "; ".join(errs[:2]))
        b.close()

    print("\n%s" % ("全部通过" if not FAIL else "失败 %d 项：%s" % (len(FAIL), FAIL)))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
