# -*- coding: utf-8 -*-
"""
全局配置：内置的阿里云百炼 API Key 和模型名。

注意：此文件已被清理，不含任何真实密钥。
开源版本请参考 config.example.py，复制后填入你自己的值：
    cp config.example.py config.py

上线前只需改这一处。
"""

# 阿里云百炼（DashScope）语音识别 ASR
DASHSCOPE_API_KEY = "sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"  # 换成你的真实 key
ASR_MODEL = "qwen-audio-3.0-asr-flash"
ASR_BASE_URL = "https://ws-xxxxxxxxxxxxxxxxxx.region.maas.aliyuncs.com"  # 业务空间域名
ASR_TIMEOUT = 300  # 秒，识别超时（长视频需更大）

# 语言支持（所有语言互译）
LANGUAGES = {
    "auto": {"name": "自动检测", "google": "auto", "baidu": "auto", "asr": "auto"},
    "zh":   {"name": "中文",     "google": "zh-CN", "baidu": "zh",   "asr": "zh"},
    "en":   {"name": "英语",     "google": "en",    "baidu": "en",   "asr": "en"},
    "th":   {"name": "泰语",     "google": "th",    "baidu": "th",   "asr": "th"},
    "ja":   {"name": "日语",     "google": "ja",    "baidu": "jp",   "asr": "ja"},
    "ko":   {"name": "韩语",     "google": "ko",    "baidu": "kor",  "asr": "ko"},
    "fr":   {"name": "法语",     "google": "fr",    "baidu": "fra",  "asr": "fr"},
    "de":   {"name": "德语",     "google": "de",    "baidu": "de",   "asr": "de"},
    "es":   {"name": "西班牙语", "google": "es",    "baidu": "spa",  "asr": "es"},
    "ru":   {"name": "俄语",     "google": "ru",    "baidu": "ru",   "asr": "ru"},
    "vi":   {"name": "越南语",   "google": "vi",    "baidu": "vie",  "asr": "vi"},
    "id":   {"name": "印尼语",   "google": "id",    "baidu": "id",   "asr": "id"},
    "ms":   {"name": "马来语",   "google": "ms",    "baidu": "ms",   "asr": "ms"},
    "ar":   {"name": "阿拉伯语", "google": "ar",    "baidu": "ara",  "asr": "ar"},
}

# 默认语言对（泰 -> 中）
SOURCE_LANG = "th"
TARGET_LANG = "zh"

# 翻译引擎（多后端，Google 不通时可切换国内）
TRANSLATE_ENGINE = "google"   # 默认引擎：google / baidu

# 百度翻译开放平台（fanyi-api.baidu.com）
BAIDU_APPID = ""                     # 填写你的 App ID
BAIDU_SECRET_KEY = ""                # 填写你的 密钥

# 授权码签名密钥（卖家自己改，别给买家）
LICENSE_SECRET = ""                  # 换成你自己的随机字符串

# 子账号 AK/SK 加密主密钥（卖家自己改，别给买家）
KEY_MASTER_SECRET = ""               # 换成你自己的随机字符串

# ============================================================
# 真实密钥从外部配置文件 secrets.json 读取（不进 git、不入代码）。
# 优先使用 secrets.json 中的值；文件缺失或无该字段时，回退到上方默认值。
# secrets.json 示例见 secrets.json.example（复制后填入真实 key）。
# ============================================================
import json
import os


def _load_secrets():
    """读取本文件同目录下的 secrets.json，返回 dict；失败返回空 dict。"""
    try:
        _p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "secrets.json")
        with open(_p, "r", encoding="utf-8") as _f:
            _d = json.load(_f)
        return _d if isinstance(_d, dict) else {}
    except Exception:
        return {}


_secrets = _load_secrets()

# 真实密钥优先从 secrets.json 读取（仅在非空时覆盖，空值回退到上方占位符）
_secrets_api_key = (_secrets.get("dashscope_api_key") or "").strip()
_secrets_base_url = (_secrets.get("asr_base_url") or "").strip()
if _secrets_api_key:
    DASHSCOPE_API_KEY = _secrets_api_key
if _secrets_base_url:
    ASR_BASE_URL = _secrets_base_url
