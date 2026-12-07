@echo off
rem 中文字幕工具 · Windows 启动器
rem 双击即可运行：自动检查 Python/依赖，启动本地服务并打开浏览器
chcp 65001 >nul
cd /d "%~dp0"

echo ==========================================
echo   中文字幕生成工具
echo ==========================================

rem 1. 检查 Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ❌ 未找到 Python。请先安装：https://www.python.org/downloads/
    echo    安装时务必勾选 "Add Python to PATH"
    pause
    exit /b 1
)

rem 2. 检查依赖，缺失则安装
python -c "import fastapi, uvicorn, dashscope, requests" >nul 2>&1
if errorlevel 1 (
    echo 📦 首次运行，安装依赖中（约1-2分钟）...
    python -m pip install fastapi uvicorn dashscope requests python-multipart --quiet
)

rem 3. 启动服务（server.py 会自动打开浏览器）
echo 🚀 启动中... 浏览器将自动打开 http://localhost:8000
echo    关闭此窗口即停止服务
python server.py
pause
