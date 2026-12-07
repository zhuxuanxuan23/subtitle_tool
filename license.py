# -*- coding: utf-8 -*-
"""
授权码机制：卖"识别时长额度"。

- 卖家用 make_license.py 生成授权码（含额度秒数 + 签名）
- 买家输入授权码，累加到本地余额
- 每次任务完成后，扣实际识别秒数
- 余额存本地 license.json

注意：本地可被改（防君子不防小人），闲鱼个人卖家够用。
"""
import base64
import hashlib
import hmac
import json
import os

import config
import paths

# ============================================================
# 本地使用模式：跳过授权/额度校验（不卖授权码时置 True；
# 恢复商业授权分发时置 False，校验逻辑不变）。
# ============================================================
LOCAL_MODE = True

# 本地余额文件（买家机器上，可执行文件所在目录，兼容 PyInstaller 单文件）
LICENSE_FILE = paths.data_path("license.json")


def _b32encode(data: bytes) -> str:
    """标准 base32 编码（授权码是复制粘贴，无需去易混淆字符）。"""
    return base64.b32encode(data).decode("ascii").rstrip("=")


def _b32decode(s: str) -> bytes:
    """标准 base32 解码。"""
    s = s.upper().replace("=", "")
    pad = "=" * ((8 - len(s) % 8) % 8)
    return base64.b32decode(s + pad)


def _sign(payload: str) -> str:
    """HMAC 签名（截断到 16 hex = 64bit，本地防篡改足够）。"""
    secret = getattr(config, "LICENSE_SECRET", "").encode("utf-8")
    full = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return full[:16]


# ============================================================
# 卖家侧：生成授权码
# ============================================================
def make_code(seconds: int, tag: str = "") -> str:
    """
    生成授权码。seconds=额度秒数，tag=备注（可选）。
    返回形如 SUB-XXXX-XXXX 的码。
    """
    payload = json.dumps({"s": int(seconds), "t": tag}, ensure_ascii=False)
    sig = _sign(payload)
    body = _b32encode((payload + "." + sig).encode("utf-8"))
    # 分组显示，加 SUB- 前缀
    groups = [body[i:i + 4] for i in range(0, len(body), 4)]
    return "SUB-" + "-".join(groups)


# ============================================================
# 买家侧：验证 + 本地余额
# ============================================================
def verify_code(code: str):
    """
    验证授权码，返回 payload dict；无效返回 None。
    """
    code = code.strip().upper().replace("SUB-", "").replace("-", "").replace(" ", "")
    try:
        raw = _b32decode(code)
        text = raw.decode("utf-8")
        payload_str, sig = text.rsplit(".", 1)
        if not hmac.compare_digest(_sign(payload_str), sig):
            return None
        return json.loads(payload_str)
    except Exception:
        return None


def _load():
    """读余额并验签。验签失败（被篡改）返回余额0，防随手改数字。"""
    try:
        with open(LICENSE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        # 验签
        payload_str = json.dumps(
            {k: v for k, v in data.items() if k != "sig"}, ensure_ascii=False
        )
        sig = data.get("sig", "")
        if not hmac.compare_digest(_sign(payload_str), sig):
            return {"balance_seconds": 0, "codes": [], "history": [], "tampered": True}
        return data
    except Exception:
        return {"balance_seconds": 0, "codes": [], "history": []}


def _save(data):
    """写余额并签名。签名覆盖余额等字段，买家改数字即失效。"""
    payload_str = json.dumps(
        {k: v for k, v in data.items() if k != "sig"}, ensure_ascii=False
    )
    data["sig"] = _sign(payload_str)
    with open(LICENSE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_balance() -> int:
    """返回剩余额度（秒）。本地模式下视为无限制。"""
    if LOCAL_MODE:
        return 999_999_999
    return int(_load().get("balance_seconds", 0))


def activate(code: str):
    """
    激活授权码：验签 -> 累加额度。
    返回 (ok, message)。
    """
    payload = verify_code(code)
    if not payload:
        return False, "授权码无效"
    seconds = int(payload.get("s", 0))
    if seconds <= 0:
        return False, "授权码额度异常"

    data = _load()
    data["balance_seconds"] = data.get("balance_seconds", 0) + seconds
    data.setdefault("codes", []).append(code)
    _save(data)
    return True, f"成功！已加 {seconds//60} 分钟额度"


def consume(seconds: int) -> bool:
    """
    扣减额度。返回是否成功（余额足够）。
    本地模式下跳过实际扣减（不写 license.json）。
    """
    if LOCAL_MODE:
        return True
    data = _load()
    bal = int(data.get("balance_seconds", 0))
    if bal < seconds:
        return False
    data["balance_seconds"] = bal - seconds
    data.setdefault("history", []).append({"consume": seconds, "left": bal - seconds})
    _save(data)
    return True


def has_credit(need: int) -> bool:
    if LOCAL_MODE:
        return True
    return get_balance() >= need
