# -*- coding: utf-8 -*-
"""
卖家侧：为每个买家打包专属版本，内置他的子账号 key（加密存储）。
用法:
  python build.py --user 张三 --key <明文AccessKeySecret>
  输出: dist/张三_字幕工具/（config 里只有加密后的 key）

买家版本中 AK/SK 以 enc:... 密文形式存在，运行时才解密，
界面只显示脱敏密文，买家拿不到完整密钥。
"""
import argparse
import os
import re
import shutil

import config
import key_secure

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 需要打包进买家版本的文件
FILES = [
    "config.py", "key_secure.py", "asr.py", "translate.py", "pipeline.py",
    "license.py", "server.py", "index.html",
    "启动.command", "启动.bat",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", required=True, help="买家名/备注")
    ap.add_argument("--key", required=True, help="该买家的阿里云子账号 key（sk-xxxx）")
    args = ap.parse_args()

    dist = os.path.join(BASE_DIR, "dist", f"{args.user}_字幕工具")
    if os.path.exists(dist):
        shutil.rmtree(dist)
    os.makedirs(dist, exist_ok=True)

    # 复制文件
    for f in FILES:
        src = os.path.join(BASE_DIR, f)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(dist, f))
            print(f"  复制 {f}")

    # 确保 macOS 启动器可执行
    cmd_path = os.path.join(dist, "启动.command")
    if os.path.exists(cmd_path):
        os.chmod(cmd_path, 0o755)

    # 加密买家 key：config 里只存密文，不落盘明文
    enc_key = key_secure.encrypt(args.key, config.KEY_MASTER_SECRET)
    cfg_path = os.path.join(dist, "config.py")
    with open(cfg_path, "r", encoding="utf-8") as fp:
        cfg = fp.read()
    cfg = re.sub(
        r'DASHSCOPE_API_KEY\s*=\s*"[^"]*"[^\n]*',
        f'DASHSCOPE_API_KEY = "{enc_key}"',
        cfg,
    )
    with open(cfg_path, "w", encoding="utf-8") as fp:
        fp.write(cfg)

    print(f"\n✅ 已生成买家专属版本: {dist}")
    print(f"   买家: {args.user}")
    print(f"   key 已加密存储（{enc_key[:18]}...），界面不显示明文")
    print("\n把这个文件夹打包发给买家即可（买家双击启动，无需填 key）")


if __name__ == "__main__":
    main()
