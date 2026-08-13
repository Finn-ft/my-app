@echo off
chcp 65001 >nul
title Data Analysis Tool
echo Starting...
cd /d "%~dp0"
python "web\app.py"
start http://localhost:5000
pause
