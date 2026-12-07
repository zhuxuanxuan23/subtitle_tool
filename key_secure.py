# -*- coding: utf-8 -*-
"""
子账号 AK/SK 加密存储。

背景：买家版本打包时会内置子账号的 AK/SK。若不加密，买家打开 config.py
就能看到完整密钥（AccessKeySecret），可拿去刷你的阿里云额度。

本模块把 AK/SK 加密成 "enc:v1:<salt>:<cipher>:<mac>" 存入 config，
运行时才解密给 dashscope 使用；界面只显示脱敏/加密后的值，绝不显示明文。

安全边界（务必知悉）：这是本地工具，解密所需密钥（KEY_MASTER_SECRET）
也在买家本地，因此只能防"顺手看"，无法防"主动逆向"——懂编程的人仍可提取。
但对普通买家足够：打开文件/界面看到的都是密文，拿不到完整 AK/SK。

依赖：纯标准库（hashlib/hmac/base64），买家无需额外安装。
"""
import base64
import hashlib
import hmac
import os

import config


def _derive_key(master: str, salt: bytes) -> bytes:
    """PBKDF2-HMAC-SHA256 派生 32 字节密钥。"""
    return hashlib.pbkdf2_hmac(
        "sha256", master.encode("utf-8"), salt, 100_000, dklen=32
    )


def _keystream(key: bytes, n: int) -> bytes:
    """HMAC-SHA256 计数器流，长度 >= n。"""
    out = b""
    c = 0
    while len(out) < n:
        out += hmac.new(key, c.to_bytes(8, "big"), hashlib.sha256).digest()
        c += 1
    return out[:n]


def encrypt(plain: str, master: str) -> str:
    """加密明文，返回 enc:v1:... 字符串（含完整性校验 MAC）。"""
    salt = os.urandom(16)
    key = _derive_key(master, salt)
    data = plain.encode("utf-8")
    ks = _keystream(key, len(data))
    cipher = bytes(a ^ b for a, b in zip(data, ks))
    mac = hmac.new(key, salt + cipher, hashlib.sha256).hexdigest()
    return (
        "enc:v1:"
        + base64.urlsafe_b64encode(salt).decode("ascii") + ":"
        + base64.urlsafe_b64encode(cipher).decode("ascii") + ":"
        + mac
    )


def decrypt(token: str, master: str) -> str:
    """解密 enc:... 字符串，返回明文；被篡改/格式错误抛异常。"""
    parts = token.split(":")
    if len(parts) != 5 or parts[1] != "v1":
        raise ValueError("密文格式不正确")
    salt = base64.urlsafe_b64decode(parts[2])
    cipher = base64.urlsafe_b64decode(parts[3])
    mac = parts[4]
    key = _derive_key(master, salt)
    expect = hmac.new(key, salt + cipher, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expect, mac):
        raise ValueError("密文校验失败（可能被篡改）")
    ks = _keystream(key, len(cipher))
    return bytes(a ^ b for a, b in zip(cipher, ks)).decode("utf-8")


def load_dashscope_key() -> str:
    """返回可用的 dashscope key（加密则解密，开发版明文原样返回）。"""
    raw = config.DASHSCOPE_API_KEY
    if raw.startswith("enc:"):
        return decrypt(raw, config.KEY_MASTER_SECRET)
    return raw


def masked_key() -> str:
    """返回用于界面显示的脱敏 key（绝不返回完整明文）。"""
    raw = config.DASHSCOPE_API_KEY
    if raw.startswith("enc:"):
        # 买家版：显示加密串前 16 位
        return raw[:16] + "..."
    if raw and not raw.startswith("sk-xxx"):
        # 开发版（卖家本地测试）：显示前 8 位，隐藏后半
        return raw[:8] + "***"
    return "未配置"
