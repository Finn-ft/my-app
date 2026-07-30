@echo off
title 数据分析工具
echo.
echo ================================================
echo   正在启动数据分析工具...
echo ================================================
echo.

:: 切换到脚本所在目录
cd /d "%~dp0"

:: Python 完整路径（如果下面路径不对，改成你电脑上 python.exe 的实际位置）
set PY=C:\Users\冯涛\AppData\Local\Programs\Python\Python311\python.exe

if not exist "%PY%" (
    echo [错误] 找不到 Python
    echo 请右键本文件 → 编辑，把 PY 变量改成你 python.exe 的路径
    pause
    exit
)

echo 正在检查依赖...
"%PY%" -c "import flask,pandas" 2>nul
if errorlevel 1 (
    echo [错误] 缺少依赖，正在安装...
    "%PY%" -m pip install flask pandas numpy scipy statsmodels scikit-learn matplotlib openpyxl -q
)

echo.
echo ================================================
echo   启动成功！
echo   浏览器即将自动打开 → http://localhost:5000
echo   如果没有自动打开，请手动在浏览器输入上面的地址
echo   按 Ctrl+C 关闭服务器
echo ================================================
echo.

:: 自动打开浏览器
start "" http://localhost:5000

:: 启动服务器
"%PY%" app.py

pause
