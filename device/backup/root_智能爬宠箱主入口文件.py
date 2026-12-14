from machine import Pin, SoftI2C
import ssd1306
import dht
import network
import time
import json
from umqtt import MQTTClient
import random
import dino   # 首页小恐龙动画模块

# ===== 配置 =====
WIFI_SSID  = "zjh"
WIFI_PASS  = "1994zjh..1110"
CLIENT_ID  = "esp32_" + str(random.randint(1000, 9999))
MQTT_HOST  = "broker.emqx.io"
TOPIC_DATA = "mydht/data"
TOPIC_CMD  = "mydht/cmd"

# GPIO 引脚
PIN_DHT   = 5   # DHT11
PIN_SCL   = 9   # OLED SCL
PIN_SDA   = 8   # OLED SDA
PIN_RELAY = 6   # 断路器/继电器 IN
PIN_LED   = 7   # 状态指示灯（可选）

# 继电器触发极性（重要！）
# 绝大多数模块:  高电平触发吸合  → False（默认）
# 如果你的模块是低电平触发（IN 低电平吸合），改成 True
RELAY_ACTIVE_LOW = False

# ===== 硬件初始化 =====
time.sleep(2)
i2c = SoftI2C(scl=Pin(PIN_SCL), sda=Pin(PIN_SDA))
oled = ssd1306.SSD1306_I2C(128, 64, i2c)
sensor = dht.DHT11(Pin(PIN_DHT))

# 断路器（继电器）GPIO6，触发极性由 RELAY_ACTIVE_LOW 决定
relay = Pin(PIN_RELAY, Pin.OUT)
relay.value(1 if RELAY_ACTIVE_LOW else 0)  # 初始断开（按极性）

# 状态灯（可选，有就接 GPIO7，没有也不报错）
try:
    led = Pin(PIN_LED, Pin.OUT)
    led.value(0)
    led_ok = True
except:
    led_ok = False

# ===== 全局状态 =====
rx_msg = ""
msg_time = 0
page = 0
page_time = 0
prev_t = None
prev_h = None
history = [50] * 20   # 湿度曲线历史（20 点 × 2 秒 = 最近 40 秒，每点 5px）
delta_t = 0
delta_h = 0
fan_on = False      # 风扇当前状态
breaker_on = False  # 断路器当前状态（与 fan_on 同步，同一 GPIO6 继电器）
fan_auto = True     # True=自动温控, False=手动
FAN_ON_TEMP  = 27   # 温度 > 27 开风扇
FAN_OFF_TEMP = 25   # 温度 < 25 关风扇（滞回，防临界抖动）
TOTAL_PAGES = 4     # 0=小恐龙, 1=温度, 2=湿度, 3=曲线
PAGE_DURATION = (15, 5, 5, 5)   # 每页停留秒数：恐龙 15s，其余 5s

# ===== 风扇/断路器控制（共用 GPIO6 继电器） =====
def fan_ctrl(on):
    global fan_on, breaker_on
    fan_on = on
    breaker_on = on  # 断路器与风扇状态同步
    # 按继电器触发极性输出电平
    if RELAY_ACTIVE_LOW:
        relay.value(0 if on else 1)  # 低电平吸合：开=0, 关=1
    else:
        relay.value(1 if on else 0)  # 高电平吸合：开=1, 关=0
    if led_ok:
        led.value(1 if on else 0)
    print("风扇/断路器:", "ON" if on else "OFF",
          "→ GPIO{} = {}".format(PIN_RELAY, relay.value()))

# ===== 自动温控 =====
def auto_fan(t):
    global fan_auto
    if not fan_auto:
        return
    if t >= FAN_ON_TEMP and not fan_on:
        fan_ctrl(True)
    elif t <= FAN_OFF_TEMP and fan_on:
        fan_ctrl(False)

# ===== MQTT 回调 =====
def on_msg(topic, msg):
    global rx_msg, msg_time, fan_auto, fan_on

    msg_str = msg.decode() if isinstance(msg, bytes) else msg

    try:
        cmd = json.loads(msg_str)
        # 控制风扇（手动接管，关闭自动温控）
        if "fan" in cmd:
            fan_auto = False
            fan_ctrl(bool(cmd["fan"]))
            return
        # 控制断路器（与风扇共用 GPIO6，状态同步）
        if "breaker" in cmd:
            fan_auto = False
            fan_ctrl(bool(cmd["breaker"]))
            print("断路器:", "闭合" if cmd["breaker"] else "断开")
            return
        # 恢复自动温控
        if "auto" in cmd:
            fan_auto = True
            return
    except:
        pass

    # 普通文本 → OLED 显示
    rx_msg = msg_str
    msg_time = time.time()

# ===== 居中文字工具 =====
def center_text(oled, text, y):
    x = 64 - len(text) * 4
    oled.text(text, x, y)

# ===== 笑脸绘制工具（圆形脸 + 眼睛 + 微笑嘴）=====
def draw_smile(oled, cx, cy, r=8):
    # 圆轮廓
    for x in range(-r, r + 1):
        for y in range(-r, r + 1):
            d = x * x + y * y
            if (r - 1) * (r - 1) <= d <= r * r:
                oled.pixel(cx + x, cy + y, 1)
    # 两只眼睛（2x2）
    for ex in (cx - r // 2, cx + r // 2):
        oled.pixel(ex, cy - r // 3, 1)
        oled.pixel(ex + 1, cy - r // 3, 1)
        oled.pixel(ex, cy - r // 3 + 1, 1)
        oled.pixel(ex + 1, cy - r // 3 + 1, 1)
    # 微笑嘴（中间下垂、两端上翘的弧线）
    half = max(1, r // 2)
    for x in range(-half, half + 1):
        yy = cy + r // 3 + 2 - int(x * x * 4.0 / (half * half))
        oled.pixel(cx + x, yy, 1)

# ===== 页面 0：小恐龙首页（动画逻辑在 dino.py，通过 dino.page_dino 调用）=====

# ===== 标题栏工具（统一风格：短标题 + 右对齐 FAN）=====
def draw_header(oled, title, fan_on):
    oled.text(title, 0, 0)
    # 右对齐，避免 F:OFF 超出屏幕被裁掉
    f = "F:" + ("ON" if fan_on else "OFF")
    oled.text(f, 128 - len(f) * 8, 0)
    oled.hline(0, 9, 128, 1)

# ===== 温度条工具（带中心值）=====
def draw_temp_bar(oled, t):
    # 外框
    oled.rect(2, 40, 124, 8, 1)
    bw = int((t - 10) / 40 * 120)
    bw = max(0, min(120, bw))
    oled.fill_rect(3, 41, bw, 6, 1)
    # 刻度：10/25/40/50
    for mark in (10, 40):
        mx = 2 + int((mark - 10) / 40 * 124)
        oled.vline(mx, 40, 8, 0)
    oled.text("10", 2, 50)
    oled.text("25", 58, 50)
    oled.text("50", 110, 50)

# ===== 湿度条工具（带分区线）=====
def draw_humi_bar(oled, h):
    oled.rect(2, 40, 124, 8, 1)
    bw = int(h / 100 * 120)
    bw = max(0, min(120, bw))
    oled.fill_rect(3, 41, bw, 6, 1)
    for mark in (30, 60, 80):
        mx = 2 + int(mark / 100 * 124)
        oled.vline(mx, 40, 8, 0)
    oled.text("0", 2, 50)
    oled.text("50", 58, 50)
    oled.text("100", 104, 50)

# ===== 页面 1：温度 =====
def page_temp(oled, t, fan_on):
    draw_header(oled, "TEMP", fan_on)

    # 趋势箭头 + 变化量（y=11）
    v = "="
    if delta_t > 0.3:    v = "^"
    elif delta_t < -0.3: v = "v"
    oled.text(v, 0, 11)
    if delta_t:
        oled.text("{:+.1f}".format(delta_t), 10, 11)

    # 大数字 + °C
    s = str(t)
    center_text(oled, s, 14)
    oled.text("o", 64 + len(s) * 4, 10)
    oled.text("C", 64 + len(s) * 4 + 10, 14)

    draw_temp_bar(oled, t)

# ===== 页面 2：湿度 =====
def page_humi(oled, h, fan_on):
    draw_header(oled, "HUMI", fan_on)

    # 趋势箭头 + 变化量
    v = "="
    if delta_h > 1:    v = "^"
    elif delta_h < -1: v = "v"
    oled.text(v, 0, 11)
    if delta_h:
        oled.text("{:+.1f}".format(delta_h), 10, 11)

    # 大数字 + %
    s = str(h)
    center_text(oled, s, 14)
    oled.text("%", 64 + len(s) * 4 + 4, 14)

    # 湿度等级
    if h < 30:      st = "DRY"
    elif h < 60:    st = "NORMAL"
    elif h < 80:    st = "MOIST"
    else:           st = "WET"
    center_text(oled, st, 26)

    draw_humi_bar(oled, h)

# ===== 页面 3：湿度曲线 =====
def page_chart(oled, h, fan_on):
    CHART_L = 18
    CHART_R = 124
    CHART_T = 11
    CHART_B = 53
    CHART_W = CHART_R - CHART_L
    CHART_H = CHART_B - CHART_T
    HUMI_MIN = 0
    HUMI_MAX = 100

    def chart_y(val):
        y = CHART_B - int((val - HUMI_MIN) * CHART_H / (HUMI_MAX - HUMI_MIN))
        return max(CHART_T, min(CHART_B, y))

    # 标题栏
    draw_header(oled, "HUMI", fan_on)

    # 坐标轴
    oled.vline(CHART_L, CHART_T, CHART_H, 1)
    oled.hline(CHART_L, CHART_B, CHART_W, 1)

    # 虚线网格（25/50/75%）
    for frac in (0.25, 0.5, 0.75):
        gy = CHART_T + int(CHART_H * frac)
        for gx in range(CHART_L, CHART_R, 3):
            if (gx // 3) % 2 == 0:
                oled.pixel(gx, gy, 1)

    # 折线（20 点，每点 5px，最近 40 秒）
    n = len(history)
    for i in range(1, n):
        y1 = chart_y(history[i - 1])
        y2 = chart_y(history[i])
        x1 = CHART_L + 1 + (i - 1) * 5
        x2 = CHART_L + 1 + i * 5
        oled.line(x1, y1, x2, y2, 1)

    # 当前点：实心小方块
    cx = CHART_L + 1 + (n - 1) * 5
    cy = chart_y(h)
    if cx < CHART_R:
        oled.fill_rect(cx - 2, cy - 2, 5, 5, 1)
        oled.fill_rect(cx - 1, cy - 1, 3, 3, 0)

    # 左侧刻度 Y：0/50/100（湿度 %）
    oled.text("0", 0, CHART_B - 8)
    oled.text("50", 0, CHART_T + CHART_H // 2 - 4)
    oled.text("100", 0, CHART_T)
    # 底部刻度 X：0/20/40（秒）
    oled.text("0", CHART_L, CHART_B + 1)
    oled.text("20", CHART_L + CHART_W // 2 - 6, CHART_B + 1)
    oled.text("40", CHART_R - 12, CHART_B + 1)

# ===== 开机欢迎画面（Hello World + 笑脸，2 秒后进入主页）=====
oled.fill(0)
center_text(oled, "Hello World", 24)
draw_smile(oled, 64, 48, 8)   # 笑脸位于文字下方居中
oled.show()
time.sleep(2)

# ===== WiFi（最多等 5 秒，不阻塞恐龙展示）=====
wifi = network.WLAN(network.STA_IF)
wifi.active(True)
wifi.connect(WIFI_SSID, WIFI_PASS)
wifi_t0 = time.ticks_ms()
while not wifi.isconnected() and time.ticks_diff(time.ticks_ms(), wifi_t0) < 5000:
    time.sleep(0.2)

# ===== MQTT（连接失败不影响运行，mqtt=None 时跳过收发）=====
mqtt = None
try:
    mqtt = MQTTClient(CLIENT_ID, MQTT_HOST)
    mqtt.connect()
    mqtt.set_callback(on_msg)
    mqtt.subscribe(str(TOPIC_CMD))
    print("MQTT OK")
except Exception as e:
    mqtt = None
    print("MQTT 失败:", e)

# ===== 主循环 =====
last_sensor = time.ticks_ms()
sensor_t = 25
sensor_h = 50

while True:
    try:
        now = time.ticks_ms()
        if mqtt is not None:
            mqtt.check_msg()

        # 每 2 秒读一次传感器
        if time.ticks_diff(now, last_sensor) >= 2000:
            sensor.measure()
            sensor_t = sensor.temperature()
            sensor_h = sensor.humidity()

            if prev_t is not None:
                delta_t = sensor_t - prev_t
                delta_h = sensor_h - prev_h
            prev_t = sensor_t
            prev_h = sensor_h

            auto_fan(sensor_t)

            history.pop(0)
            history.append(sensor_h)

            payload = json.dumps({
                "t": sensor_t, "h": sensor_h,
                "fan": 1 if fan_on else 0,
                "breaker": 1 if breaker_on else 0,
                "auto": 1 if fan_auto else 0
            })
            if mqtt is not None:
                mqtt.publish(TOPIC_DATA, payload)
                mqtt.check_msg()

            last_sensor = now

        # 翻页（恐龙页 15 秒，其余页 5 秒）
        if time.time() - page_time > PAGE_DURATION[page]:
            page = (page + 1) % TOTAL_PAGES
            page_time = time.time()

        # 小恐龙动画更新（每 0.4 秒切帧，迈步前进）
        dino.dino_update()

        # 绘制当前页面
        oled.fill(0)
        if page == 0:
            dino.page_dino(oled, sensor_t, sensor_h, fan_on)
        elif page == 1:
            page_temp(oled, sensor_t, fan_on)
        elif page == 2:
            page_humi(oled, sensor_h, fan_on)
        elif page == 3:
            page_chart(oled, sensor_h, fan_on)
        oled.show()

    except Exception as e:
        err = str(e)[:20]
        print("ERR:", err)
        oled.fill(0)
        center_text(oled, "Error", 20)
        oled.text(err, 0, 38)
        oled.show()

    time.sleep(0.2)


