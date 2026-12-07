# -*- coding: utf-8 -*-
"""
卖家侧：macOS 编译成品打包（不卖源码，卖可执行文件）。

用法:
  python build_exe.py --user 张三 --key <买家百炼API-KEY>
  输出: dist/张三_字幕工具/字幕工具（单文件可执行，macOS）

买家双击"字幕工具"即用：内置 Python + 全部依赖，无需装任何东西。
源码被编译成二进制，买家看不到 .py，也看不到解密逻辑和 key。
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

import config
import key_secure

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 需要编译进成品的源码（build.py/create_ram_users.py 等卖家工具不打包）
SRC_FILES = [
    "config.py", "key_secure.py", "paths.py", "asr.py", "translate.py",
    "pipeline.py", "license.py", "server.py",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", required=True, help="买家名/备注")
    ap.add_argument("--key", required=True, help="买家百炼 API-KEY（sk-ws-xxx）")
    args = ap.parse_args()

    work = os.path.join(BASE_DIR, "build_work")
    dist = os.path.join(BASE_DIR, "dist", f"{args.user}_字幕工具")
    if os.path.exists(work):
        shutil.rmtree(work)
    if os.path.exists(dist):
        shutil.rmtree(dist)
    os.makedirs(work, exist_ok=True)
    os.makedirs(dist, exist_ok=True)

    # 1. 复制源码 + 加密 key（config 只存密文）
    for f in SRC_FILES:
        shutil.copy2(os.path.join(BASE_DIR, f), os.path.join(work, f))
    shutil.copy2(os.path.join(BASE_DIR, "index.html"), os.path.join(work, "index.html"))

    enc_key = key_secure.encrypt(args.key, config.KEY_MASTER_SECRET)
    cfg_path = os.path.join(work, "config.py")
    with open(cfg_path, "r", encoding="utf-8") as fp:
        cfg = fp.read()
    cfg = re.sub(
        r'DASHSCOPE_API_KEY\s*=\s*"[^"]*"[^\n]*',
        f'DASHSCOPE_API_KEY = "{enc_key}"',
        cfg,
    )
    with open(cfg_path, "w", encoding="utf-8") as fp:
        fp.write(cfg)

    # 2. 定位虚拟环境 python（含 pyinstaller）
    venv_python = os.path.join(
        os.path.dirname(BASE_DIR), "thui_subtitle", ".venv", "bin", "python"
    )
    if not os.path.exists(venv_python):
        venv_python = sys.executable

    # 3. PyInstaller 编译单文件（含 index.html 资源 + uvicorn 动态导入 + 内置 ffmpeg）
    print("编译中（单文件，含依赖+ffmpeg，约1-3分钟）...")
    ffmpeg_dir = os.path.join(BASE_DIR, "ffmpeg_bin")
    cmd = [
        venv_python, "-m", "PyInstaller",
        "--onefile", "--clean", "--noconfirm",
        "--name", "subtitle_tool",
        "--add-data", f"{os.path.join(BASE_DIR, 'index.html')}:.",
        "--add-binary", f"{os.path.join(ffmpeg_dir, 'ffmpeg')}:bin",
        "--add-binary", f"{os.path.join(ffmpeg_dir, 'ffprobe')}:bin",
        "--hidden-import", "uvicorn.logging",
        "--hidden-import", "uvicorn.loops.auto",
        "--hidden-import", "uvicorn.protocols.http.auto",
        "--hidden-import", "uvicorn.protocols.websockets.auto",
        "--hidden-import", "uvicorn.lifespan.on",
        "--distpath", os.path.join(work, "out"),
        "--workpath", os.path.join(work, "build"),
        "--specpath", work,
        "server.py",
    ]
    r = subprocess.run(cmd, cwd=work)
    if r.returncode != 0:
        print("❌ 编译失败，请查看上方日志")
        sys.exit(1)

    # 4. 取产物并命名
    built = os.path.join(work, "out", "subtitle_tool")
    if not os.path.exists(built):
        print("❌ 未找到编译产物")
        sys.exit(1)
    final = os.path.join(dist, "字幕工具")
    shutil.copy2(built, final)
    os.chmod(final, 0o755)

    # 清理工作目录
    shutil.rmtree(work, ignore_errors=True)

    print(f"\n✅ macOS 成品: {final}")
    print(f"   买家: {args.user}")
    print(f"   key 已加密内置（{enc_key[:18]}...）")
    print("\n把这个单文件发给买家（macOS）即可，双击启动，无需装 Python/依赖")


if __name__ == "__main__":
    main()
