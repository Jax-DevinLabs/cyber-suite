@echo off
chcp 65001 >nul
title Cyber Suite - Preview Studio
cd /d "%~dp0"
set "PY=D:/workSpace/Thonny/python.exe"
if not exist "%PY%" set "PY=python"
rem 用法： STUDIO.bat            打开预览台（默认端口 8765）
rem        STUDIO.bat winter     指定起始主题
"%PY%" "%~dp0preview_studio.py" --theme %~1
if errorlevel 1 pause
