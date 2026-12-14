@echo off
chcp 65001 >nul
rem ============================================================
rem  通用预览入口：预览任意设备项目的运行效果
rem  用法：
rem    scripts\preview.bat                      预览 device（默认主题）
rem    scripts\preview.bat device winter        指定主题
rem    scripts\preview.bat esp32-cyber-aquarium 预览归档的旧项目
rem ============================================================
setlocal
set "ROOT=%~dp0.."
set "PY=D:\workSpace\Thonny\python.exe"
if not exist "%PY%" set "PY=python"
set "SIM=%ROOT%\esp32-simulator\esp32_sim.py"

set "PRJ=%~1"
if "%PRJ%"=="" set "PRJ=device"
set "THEME=%~2"

if "%THEME%"=="" goto plain
"%PY%" "%SIM%" --project "%ROOT%\%PRJ%" --scale 2 --theme %THEME%
goto done
:plain
"%PY%" "%SIM%" --project "%ROOT%\%PRJ%" --scale 2
:done
endlocal
