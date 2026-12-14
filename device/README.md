# device · 开发板固件与主题

ESP32-S3 N16R8 + ST7789 240×240。**这一层的职责是"装主题、跑主题"，不产出具体动画。**

## 结构

```
device/
├─ README.md
├─ PREVIEW.bat            双击预览（PREVIEW.bat winter 指定主题）
├─ firmware/              ← 整个目录就是烧到板子上的内容
│   ├─ main.py               引导 + 主循环 + 热切换（不画任何东西）
│   ├─ core/
│   │   ├─ canvas.py         画布：px/glow/line/circle + rgb/tint
│   │   ├─ display.py        ST7789 驱动（唯一知道引脚的地方）
│   │   ├─ themes.py         主题发现与加载
│   │   ├─ config.py         配置持久化（限频写盘）
│   │   └─ bridge.py         设备↔网页 的唯一出入口（现在空实现）
│   ├─ themes/
│   │   ├─ fireworks/        theme.json + theme.py + preview.gif
│   │   └─ winter/
│   └─ cfg.json(可选)        运行时生成，不进 git
├─ docs/                  烧录与接线、主题开发指南、性能实测
├─ rules/                 设备端专属约束
└─ tools/                 主题打包、批量校验
```

## 现在能做什么

```bat
PREVIEW.bat              :: 烟花（默认）
PREVIEW.bat winter       :: 圣诞
```

## 加一个主题（不用改框架）

1. 复制 `firmware/themes/winter/` → 改名 `halloween/`
2. 改 `theme.json`（id/name/params/actions）
3. 改 `theme.py` 的 `setup/update/draw`
4. `PREVIEW.bat halloween` 看效果
5. `python ../scripts/validate_themes.py` 过校验
6. `python ../scripts/snapshot_theme.py --theme halloween --gif firmware/themes/halloween/preview.gif`

规范见 `../docs/01-主题框架设计.md`。

## 烧录

把 `firmware/` 里所有东西（`main.py`、`core/`、`themes/`）传到板子根目录，复位。
接线与排错见 `docs/烧录与接线.md`。

## 已知约束

- N16R8 有 8 MB PSRAM，双缓冲（230 KB）没问题；**没 PSRAM 的板子要改分块刷屏**。
- MicroPython 堆碎片敏感：切主题必须 `gc.collect()`。
- 当前 25fps 上限由 SPI 40MHz + 绘制耗时共同决定，实测见 `docs/性能实测.md`。
