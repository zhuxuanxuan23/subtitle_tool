#!/bin/bash
# 中文字幕工具 · macOS 启动器
# 双击即可运行：自动检查 Python/依赖，启动本地服务并打开浏览器
cd "$(dirname "$0")"

echo "=========================================="
echo "  中文字幕生成工具"
echo "=========================================="

# 1. 检查 Python3
if ! command -v python3 >/dev/null 2>&1; then
    echo "❌ 未找到 Python3。请先安装：https://www.python.org/downloads/"
    echo "   安装时勾选 'Add Python to PATH'"
    read -p "按回车退出..."
    exit 1
fi

# 2. 检查依赖，缺失则安装
python3 -c "import fastapi, uvicorn, dashscope, requests" >/dev/null 2>&1
if [ $? -ne 0 ]; then
    echo "📦 首次运行，安装依赖中（约1-2分钟）..."
    python3 -m pip install fastapi uvicorn dashscope requests python-multipart --quiet
fi

# 3. 启动服务（server.py 会自动打开浏览器）
echo "🚀 启动中... 浏览器将自动打开 http://localhost:8000"
echo "   关闭此窗口即停止服务"
python3 server.py
