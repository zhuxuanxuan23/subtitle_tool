# -*- coding: utf-8 -*-
"""
全局配置模板（开源示例）。

使用前请复制为 config.py 并填入你自己的真实值：
    cp config.example.py config.py

上线前只需改这一处。
"""

# ============================================================
# 阿里云百炼（DashScope）—— 语音识别 ASR
# 申请：阿里云控制台 → 百炼 → API-KEY 管理 → 创建 API-KEY
# 注意：
#   - 模型 qwen-audio-asr 已废弃，改用 qwen-audio-3.0-asr-flash
#   - 业务空间专属域名（旧 dashscope.aliyuncs.com 2026-09-30 起维护）
#   - key 用 sk-ws- 开头的业务空间 API-KEY（打包版本加密内置）
# ============================================================
DASHSCOPE_API_KEY = "sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"  # ← 换成你的真实 key
ASR_MODEL = "qwen-audio-3.0-asr-flash"
ASR_BASE_URL = "https://ws-xxxxxxxxxxxxxxxxxx.region.maas.aliyuncs.com"  # 业务空间域名
ASR_TIMEOUT = 300  # 秒，识别超时（长视频需更大）

# ============================================================
# 语言支持（所有语言互译）
# 界面用统一 key，底层按引擎给各自的语言码
#   google: Google 翻译码   baidu: 百度翻译码   asr: 语音识别码
# ============================================================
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

# ============================================================
# 翻译引擎（多后端，Google 不通时可切换国内）
#   google : Google 免费接口，无需 key，需能访问 googleapis（可能被墙）
#   baidu  : 百度翻译开放平台，免费每月 5 万字符，需注册拿 key
# ============================================================
TRANSLATE_ENGINE = "google"   # 默认引擎：google / baidu

# 百度翻译开放平台（fanyi-api.baidu.com）
# 注册：https://fanyi-api.baidu.com/  → 开发者中心 → 免费标准版
BAIDU_APPID = ""                     # 填写你的 App ID
BAIDU_SECRET_KEY = ""                # 填写你的 密钥

# ============================================================
# 授权码签名密钥（卖家自己改，别给买家）
# 改了之后旧的授权码会全部失效
# ============================================================
LICENSE_SECRET = ""                  # ← 换成你自己的随机字符串

# ============================================================
# 子账号 AK/SK 加密主密钥（卖家自己改，别给买家）
# 打包时用它把买家的 AccessKeySecret 加密存进 config，
# 界面/文件里只有密文，买家拿不到完整 AK/SK。
# 注意：买家本地也有此值，属"防君子"，懂逆向者仍可提取。
# ============================================================
KEY_MASTER_SECRET = ""               # ← 换成你自己的随机字符串
