@echo off
chcp 65001 >nul
title Cyber Suite - 鱼缸（ImageGen精灵）
cd /d "%~dp0"
set "PY=D:/workSpace/Thonny/python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" "%~dp0..\esp32-simulator\esp32_sim.py" --project "%~dp0" --scale 3 --theme aquarium
