# ESP32 通用桌面模拟器（一处维护，所有赛博项目共用）

在电脑上预览 MicroPython 固件效果，不用烧录。跑的是项目 `main.py` 的**原代码**。

## 给一个新项目接入（只需 2 步）

**第 1 步：确认项目符合约定**
- 有 `main.py`（在根目录或 `src/` 子目录）
- `main.py` 里定义了 `W` / `H`（屏幕宽高）
- `main.py` 里有 `main()` 函数，内部无限循环通过 `SPI.write(帧缓冲)` 刷屏
- 帧缓冲是 RGB565 字节流，长度 = `W*H*2`

**第 2 步：在项目根目录放一个 `PREVIEW.bat`（双击即预览）**

内容如下（把项目路径换成实际路径，或直接用 `%~dp0` 表示 bat 所在目录）：

```bat
@echo off
chcp 65001 >nul
set "PY=D:\workSpace\Thonny\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" "D:\workSpace\esp32-simulator\esp32_sim.py" --project "%~dp0" --scale 2
pause
```

说明：系统 PATH 里的 `python` 是微软商店占位符（不可用），所以优先用 Thonny 自带的
`D:\workSpace\Thonny\python.exe`（已装好 Pillow）。这段 bat 可直接复制到每个新项目。

双击这个 bat → 弹出模拟器窗口 = 该项目的实时画面。

## 直接用命令行

```
python "D:\workSpace\esp32-simulator\esp32_sim.py" --project "D:/projeck_work/esp32-cyber-aquarium"
python esp32_sim.py --project <dir> --scale 3     # 放大3倍
python esp32_sim.py --project <dir> --fps 24      # UI刷新24帧
python esp32_sim.py                                # 默认当前目录
```

## 在 Thonny 里用

1. Thonny 打开 `esp32_sim.py`
2. 解释器选「此电脑 / This computer」（不是 MicroPython 设备）
3. 运行配置里加参数：`--project "D:/你的项目路径"`
4. F5 运行

或者更简单：直接双击项目的 `PREVIEW.bat`，不经过 Thonny。

## 依赖

- tkinter（Python 自带）
- Pillow：`pip install pillow`

## 原理

mock `machine.Pin` / `machine.SPI`，让项目 main.py 原样在电脑 Python 跑；
`SPI.write()` 收到整帧字节流（长度 W*H*2）时捕获，转成图像用 Tk 窗口显示。
固件代码一个字都不用改。

## 为什么不做成 Thonny 插件

插件要装包、改菜单，机制重且绑死 Thonny 版本；通用脚本 + bat 更轻、跨编辑器、
改一次所有项目受益。
