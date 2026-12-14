@echo off
chcp 65001 >nul
title Cyber Suite Device - Desktop Preview
cd /d "%~dp0"

rem 优先用 Thonny 自带 Python（已装 Pillow），回退 PATH
set "PY=D:\workSpace\Thonny\python.exe"
if not exist "%PY%" set "PY=python"
set "SIM=%~dp0..\esp32-simulator\esp32_sim.py"

rem 用法：
rem   PREVIEW.bat            跑 device/cfg.json 里指定的主题
rem   PREVIEW.bat aquarium   指定主题（推荐，鱼缸）
if "%~1"=="" goto plain
"%PY%" "%SIM%" --project "%~dp0" --scale 2 --theme %~1
goto done
:plain
"%PY%" "%SIM%" --project "%~dp0" --scale 2
:done

if errorlevel 1 (
    echo.
    echo [ERROR] 模拟器启动失败，检查 Python 与 Pillow
    pause
)
