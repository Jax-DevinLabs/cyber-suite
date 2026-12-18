# -*- coding: utf-8 -*-
"""_boot_capture.py —— 占住串口触发 reset，完整抓启动输出。临时脚本。"""
import time
import serial

ser = serial.Serial("COM5", 115200, timeout=1)
out = []


def pump(sec):
    t0 = time.time()
    while time.time() - t0 < sec:
        d = ser.read(4096)
        if d:
            out.append(d.decode(errors="replace"))


# 软中断进 REPL（连打两次 Ctrl-C），再发 reset
ser.write(b"\r\x03\x03")
time.sleep(0.5)
ser.write(b"import machine; machine.reset()\r\n")
pump(2)
# reset 后板子重新跑 main.py，继续监听启动全过程
pump(25)
ser.close()
txt = "".join(out)
print(txt[-4000:])
