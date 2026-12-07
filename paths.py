# -*- coding: utf-8 -*-
"""
路径适配：兼容 PyInstaller 单文件模式（macOS 编译成品）。

PyInstaller 单文件打包后：
  - 程序解压到临时目录（sys._MEIPASS），__file__ 指向该临时目录，重启会变
  - 若仍按 __file__ 写 license.json / uploads，余额会丢失、上传文件进临时目录

区分两类路径：
  - 资源（只读，打包进二进制的）：index.html 等 → resource_path()
  - 数据（可写，买家机器持久化）：license.json、uploads/ → data_path()

data_path() 落到可执行文件所在目录（买家双击哪个位置，数据就存哪），
买家把工具放桌面/文件夹运行，license.json 就写在旁边，稳定不丢。
"""
import os
import sys


def _frozen() -> bool:
    """是否运行在 PyInstaller 打包环境。"""
    return getattr(sys, "frozen", False)


def resource_path(rel: str) -> str:
    """只读资源路径（index.html 等打包进二进制的内容）。"""
    if _frozen():
        # PyInstaller 单文件：资源解压在临时 _MEIPASS 目录
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, rel)


def data_path(rel: str) -> str:
    """可写数据路径（license.json、uploads/ 等买家本地持久化）。"""
    if _frozen():
        # 单文件：落在可执行文件旁，买家机器上稳定
        base = os.path.dirname(os.path.abspath(sys.executable))
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, rel)


def base_dir() -> str:
    """当前程序根目录（供打印提示等）。"""
    if _frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def ffmpeg_path() -> str:
    """定位 ffmpeg 可执行：优先打包内置（_MEIPASS/bin/），回退系统 PATH。

    编译成品内置了 ffmpeg，买家 Mac 无需自己装（双击即用）。
    找不到时返回 'ffmpeg'，让 subprocess 按 PATH 找（开发环境）。
    """
    if _frozen():
        cand = os.path.join(getattr(sys, "_MEIPASS", ""), "bin", "ffmpeg")
        if os.path.exists(cand) and os.access(cand, os.X_OK):
            return cand
    return "ffmpeg"
