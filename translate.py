# -*- coding: utf-8 -*-
"""
翻译模块：多后端免费翻译
  1. google —— Google 免费接口（无需 key，需能访问 googleapis，可能被墙）
  2. baidu  —— 百度翻译开放平台（免费每月 5 万字符，需注册拿 key）

对外统一接口：translate_batch(texts, engine=None, sl, tl)
engine 为 None 时用 config.TRANSLATE_ENGINE（默认）。
支持自动降级：主引擎失败时，若指定了 fallback 则切换。
"""
import hashlib
import random
import re
import sys
import time

import requests

import config

HEADERS = {"User-Agent": "Mozilla/5.0"}

# ============================================================
# Google 翻译（免费接口）
# ============================================================
G_URL = "https://translate.googleapis.com/translate_a/single"
G_PROXIES_TO_TRY = [
    None,
    {"http": "http://127.0.0.1:7890", "https": "http://127.0.0.1:7890"},
    {"http": "http://127.0.0.1:1080", "https": "http://127.0.0.1:1080"},
]
_g_proxy = None
_g_tested = False


def _g_find_proxy():
    global _g_proxy, _g_tested
    if _g_tested:
        return _g_proxy
    for proxies in G_PROXIES_TO_TRY:
        try:
            r = requests.get(G_URL, params={
                "client": "gtx", "sl": "th", "tl": "zh-CN", "dt": "t", "q": "hello",
            }, headers=HEADERS, proxies=proxies, timeout=8)
            if r.status_code == 200:
                _g_proxy = proxies
                break
        except Exception:
            continue
    _g_tested = True
    return _g_proxy


def _google(texts, sl, tl):
    """Google 批量翻译（\\n 连接一次请求）。"""
    if not texts:
        return []
    joined = "\n".join(texts)
    payload = {"client": "gtx", "sl": sl, "tl": tl, "dt": "t", "q": joined}
    proxies = _g_find_proxy()
    last_err = None
    for attempt in range(3):
        try:
            r = requests.post(G_URL, data=payload, headers=HEADERS,
                              proxies=proxies, timeout=40)
            # Google 免费接口限流：429 或跳转 sorry（人机验证页）→ 短退避重试
            if r.status_code == 429 or "sorry" in r.url:
                wait = 3 * (attempt + 1)
                print(f"  [google] 限流(429)，等待 {wait}s 重试...", file=sys.stderr)
                time.sleep(wait)
                _g_tested = False
                proxies = _g_find_proxy()
                continue
            r.raise_for_status()
            data = r.json()
            trans = "".join(seg[0] for seg in data[0] if seg and seg[0])
            parts = trans.split("\n")
            if len(parts) >= len(texts):
                return parts[:len(texts)]
            return parts + [""] * (len(texts) - len(parts))
        except Exception as e:
            last_err = e
            print(f"  [google] 重试 {attempt+1}: {e}", file=sys.stderr)
            time.sleep(2 * (attempt + 1))
            _g_tested = False
            proxies = _g_find_proxy()
    raise RuntimeError(
        f"Google 翻译接口限流（免费接口有 IP 频率限制，通常几分钟后恢复），"
        f"请稍后再试，或改用百度翻译（在 config.py 填 BAIDU_APPID/BAIDU_SECRET_KEY）: {last_err}"
    )


# ============================================================
# 百度翻译（免费开放平台）
# ============================================================
B_URL = "https://fanyi-api.baidu.com/api/trans/vip/translate"


def _baidu_sign(appid, q, salt, secret):
    """百度签名：md5(appid + q + salt + secret)"""
    raw = f"{appid}{q}{salt}{secret}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def _baidu(texts, sl, tl):
    """百度翻译。注意：百度不支持 \\n 批量，需逐条。"""
    if not texts:
        return []
    appid = config.BAIDU_APPID
    secret = config.BAIDU_SECRET_KEY
    if not appid or not secret:
        raise RuntimeError("百度翻译未配置 key（请在 config.py 填 BAIDU_APPID / BAIDU_SECRET_KEY）")

    results = []
    for q in texts:
        if not q.strip():
            results.append("")
            continue
        salt = str(random.randint(10000, 99999))
        sign = _baidu_sign(appid, q, salt, secret)
        data = {"q": q, "from": sl, "to": tl,
                "appid": appid, "salt": salt, "sign": sign}
        last_err = None
        for attempt in range(3):
            try:
                r = requests.get(B_URL, params=data, headers=HEADERS, timeout=20)
                r.raise_for_status()
                j = r.json()
                if "trans_result" in j:
                    results.append("".join(t["dst"] for t in j["trans_result"]))
                    break
                # 错误码
                err = j.get("error_code", "")
                if err == "54001":  # 签名错误
                    raise RuntimeError("百度签名错误，检查 APPID/密钥")
                raise RuntimeError(f"百度返回 {j}")
            except Exception as e:
                last_err = e
                time.sleep(1.5)
        else:
            raise RuntimeError(f"百度翻译失败: {last_err}")
    return results


# ============================================================
# 统一入口
# ============================================================
ENGINES = {
    "google": lambda texts, sl, tl: _google(texts, sl, tl),
    "baidu": lambda texts, sl, tl: _baidu(texts, sl, tl),
}


def _lang_code(lang, engine):
    """把界面语言码映射成引擎特定码（google/baidu 的码不同）。"""
    l = config.LANGUAGES.get(lang)
    if l:
        return l.get(engine, lang)
    return lang


def translate_batch(texts, engine=None, sl="th", tl="zh", fallback="google"):
    """
    翻译一组文本。engine 为 None 用 config.TRANSLATE_ENGINE。
    sl/tl 传界面语言码（如 'th'/'zh'），内部按引擎映射。
    主引擎失败时，自动降级到 fallback。
    """
    engine = engine or getattr(config, "TRANSLATE_ENGINE", "google")
    if engine not in ENGINES:
        engine = "google"

    try:
        return ENGINES[engine](texts, _lang_code(sl, engine), _lang_code(tl, engine))
    except Exception as e:
        # 降级
        fb = fallback if fallback != engine else None
        if fb and fb in ENGINES:
            print(f"  [{engine}] 不可用，降级到 [{fb}]", file=sys.stderr)
            return ENGINES[fb](texts, _lang_code(sl, fb), _lang_code(tl, fb))
        raise


# ============================================================
# SRT 文件操作
# ============================================================
def parse_srt(path):
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    blocks = re.split(r"\r?\n\r?\n", content.strip())
    subs = []
    for block in blocks:
        lines = block.strip().splitlines()
        if len(lines) < 2:
            continue
        idx = lines[0].strip()
        if not idx.isdigit():
            continue
        timecode = lines[1].strip()
        text = "\n".join(lines[2:]).strip()
        subs.append((idx, timecode, text))
    return subs


def write_srt(path, results):
    with open(path, "w", encoding="utf-8") as f:
        for idx, tc, tr in results:
            f.write(f"{idx}\n{tc}\n{tr}\n\n")


def translate_subs(subs, batch_size=30, sl="th", tl="zh", engine=None,
                   progress_cb=None):
    """
    直接翻译内存中的字幕文本列表，返回翻译后的文本列表。
    subs: list of (start, end, text) 或任意含 text 的元组。
    分批处理，带进度回调。
    """
    texts = [t for _, _, t in subs]
    results = []
    total = len(texts)
    for i in range(0, total, batch_size):
        chunk = texts[i:i + batch_size]
        results.extend(translate_batch(chunk, engine=engine, sl=sl, tl=tl))
        if progress_cb:
            progress_cb(min(i + len(chunk), total), f"翻译中 {min(i+len(chunk), total)}/{total}")
    return results


def translate_srt_file(src_path, dst_path, batch_size=30, sl="th", tl="zh",
                       engine=None, progress_cb=None):
    """翻译整个 SRT 文件。"""
    subs = parse_srt(src_path)
    total = len(subs)
    if total == 0:
        return 0

    results = []
    for i in range(0, total, batch_size):
        chunk = subs[i:i + batch_size]
        texts = [t for _, _, t in chunk]
        translated = translate_batch(texts, engine=engine, sl=sl, tl=tl)
        for (idx, tc, _), tr in zip(chunk, translated):
            results.append((idx, tc, tr))
        if progress_cb:
            progress_cb(i + len(chunk), f"翻译中 {i+len(chunk)}/{total}")

    write_srt(dst_path, results)
    return total
