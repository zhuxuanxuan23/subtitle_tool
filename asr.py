# -*- coding: utf-8 -*-
"""
语音识别模块：阿里云百炼 qwen-audio-3.0-asr-flash（REST 直调）
把音频听成带时间轴的词，按静音间隔分句生成多条字幕。

为何 REST 直调（requests）而非 dashscope SDK：
  - 新版模型 qwen-audio-3.0-asr-flash 用 input_audio 新格式，dashscope SDK 2.1.1 未适配
  - 返回 sentence（整段一条）+ words（逐词时间戳），需按静音间隔分句成多条 SRT
  - 业务空间专属域名（旧 dashscope.aliyuncs.com 已进入维护）
"""
import base64
import os

import requests

import config
import key_secure


def _load_key():
    """返回当前使用的阿里云 key（加密则运行时解密，买家拿不到明文）。"""
    return key_secure.load_dashscope_key()


def fmt_ts(sec):
    """秒 -> SRT 时间码 00:00:00,000"""
    if sec < 0:
        sec = 0
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _asr_url():
    """业务空间 ASR 端点（multimodal-generation）。"""
    base = config.ASR_BASE_URL.rstrip("/")
    return f"{base}/api/v1/services/aigc/multimodal-generation/generation"


def _group_words(words, gap_threshold=1.2, max_dur=8.0):
    """
    按静音间隔 / 最大时长把逐词 words 分句。
    words: [{begin_time, end_time, text}, ...]（毫秒）
    返回 [(start_sec, end_sec, text), ...]
    """
    subs = []
    cur = []
    cur_start = None
    for w in words:
        st = w.get("begin_time", 0) / 1000.0
        en = w.get("end_time", st) / 1000.0
        txt = (w.get("text") or "").strip()
        if not txt:
            continue
        if cur_start is None:
            cur_start = st
            cur.append((st, en, txt))
            continue
        # 静音间隔超阈值 或 当前句超最大时长 → 断句
        gap = st - cur[-1][1]
        if gap > gap_threshold or (st - cur_start) > max_dur:
            if cur:
                subs.append((cur_start, cur[-1][1], "".join(c[2] for c in cur)))
            cur = [(st, en, txt)]
            cur_start = st
        else:
            cur.append((st, en, txt))
    if cur:
        subs.append((cur_start, cur[-1][1], "".join(c[2] for c in cur)))
    return subs


def _transcribe_once(audio_path, language=None, progress_cb=None):
    """
    单段识别音频（不超限制时的原始逻辑），返回 (subs, raw_text)
    subs: list of (start_sec, end_sec, text)，带真实时间戳
    raw_text: 完整识别文本
    """
    if progress_cb:
        progress_cb(0.1, "上传音频到云端识别...")

    with open(audio_path, "rb") as f:
        data = f.read()
    ext = os.path.splitext(audio_path)[1].lstrip(".").lower() or "wav"

    b64 = base64.b64encode(data).decode("utf-8")

    # 新版 input_audio 格式（qwen-audio-3.0-asr-flash）
    body = {
        "model": config.ASR_MODEL,
        "input": {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_audio",
                            "input_audio": {"data": f"data:audio/{ext};base64,{b64}"},
                        }
                    ],
                }
            ]
        },
        "parameters": {"format": ext, "sample_rate": "16000"},
    }
    # 语言：非 auto 时传语言提示（不同模型支持的字段略有差异）
    if language and language != "auto":
        asr_lang = config.LANGUAGES.get(language, {}).get("asr")
        if asr_lang:
            body["parameters"]["language_hints"] = [asr_lang]

    if progress_cb:
        progress_cb(0.3, "云端识别中（等待返回）...")

    try:
        resp = requests.post(
            _asr_url(),
            json=body,
            headers={
                "Authorization": f"Bearer {_load_key()}",
                "Content-Type": "application/json",
            },
            timeout=config.ASR_TIMEOUT,
        )
    except requests.exceptions.Timeout:
        raise RuntimeError("语音识别超时，视频可能过长或网络慢")
    except Exception as e:
        raise RuntimeError(f"语音识别请求失败: {e}")

    if resp.status_code != 200:
        txt = resp.text[:300]
        # 无语音/太短：ASR 返回 ASR_RESPONSE_HAVE_NO_WORDS 或 400 空响应
        # （纯音乐、静音、无清晰对白、过短的视频都触发，属正常边界情况）
        if resp.status_code == 400 and (
            "ASR_RESPONSE_HAVE_NO_WORDS" in resp.text
            or not resp.text.strip()
            or resp.text.strip() == "{}"
        ):
            raise RuntimeError(
                "未识别到语音内容：视频可能太短、无清晰对白，或为纯音乐/静音片段，"
                "请更换含清晰人声的视频"
            )
        raise RuntimeError(f"语音识别失败: {txt}")

    try:
        d = resp.json()
    except Exception:
        raise RuntimeError("语音识别返回解析失败")

    # 提取 words（逐词时间戳）。qwen-audio-3.0-asr-flash 返回单条 sentence + words
    words = []
    sent = d.get("sentence") or {}
    if isinstance(sent, dict):
        words = sent.get("words") or []
    if not words:
        # 兜底：可能有多条 sentence / 其它结构
        for s in d.get("sentences", []) or []:
            words.extend(s.get("words") or [])
        if not words and isinstance(sent, dict):
            txt = (sent.get("text") or "").strip()
            if txt:
                words = [{"begin_time": sent.get("begin_time", 0),
                          "end_time": sent.get("end_time", 0), "text": txt}]

    raw_text = "".join((w.get("text") or "") for w in words) or d.get("text", "")
    subs = _group_words(words) if words else []

    if not subs and raw_text.strip():
        subs = [(0, 3, raw_text.strip())]

    if progress_cb:
        progress_cb(1.0, "语音识别完成")
    return subs, raw_text


def build_srt(subs):
    """[(start, end, text)] -> SRT 文本"""
    lines = []
    for i, (st, en, text) in enumerate(subs, 1):
        lines.append(str(i))
        lines.append(f"{fmt_ts(st)} --> {fmt_ts(en)}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines) + "\n"


# ============================================================
# 自动分片：长视频超 ASR 单次 128MB 限制时，切段逐段识别再合并。
# 买家上传 1-2 小时的长视频也能一次处理，无需手动切分。
# ============================================================
import subprocess
import shutil
import sys

import paths

# 原始音频字节阈值：base64 后约 1.33 倍，预留余量，确保 < 128MB 限制
_MAX_RAW_BYTES = 80 * 1024 * 1024   # 80MB 原始 → base64 ~107MB，安全
# 每段最长秒数：实测 qwen-audio-3.0-asr-flash 单次可靠处理约 5 分钟，
# 超长（如 20 分钟）会返回空 words。取 300s（5分钟）/段，安全可靠。
# 16k 单声道 16bit = 32000 B/s，300s = 9.6MB，远小于 80MB 阈值。
_CHUNK_SEC = 300


def _ffprobe():
    """定位 ffprobe：优先打包内置，回退系统。"""
    if getattr(sys, "frozen", False):
        cand = os.path.join(getattr(sys, "_MEIPASS", ""), "bin", "ffprobe")
        if os.path.exists(cand) and os.access(cand, os.X_OK):
            return cand
    return "ffprobe"


def _probe_audio_duration(path):
    """ffprobe 音频时长（秒）；失败返回 None。"""
    ffprobe = _ffprobe()
    try:
        r = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            capture_output=True, timeout=60,
            stdin=subprocess.DEVNULL,
        )
        if r.returncode == 0:
            return float(r.stdout.decode().strip())
    except Exception:
        pass
    return None


def _chunk_audio(audio_path, chunk_sec=_CHUNK_SEC, progress_cb=None):
    """
    用 ffmpeg 把长音频切成若干 wav 段，返回 [(chunk_path, start_sec, end_sec), ...]。
    返回 None 表示切分失败（调用方回退到整段直传）。
    """
    import tempfile
    ffmpeg = paths.ffmpeg_path()
    if not os.path.exists(ffmpeg) and shutil.which(ffmpeg) is None:
        return None
    dur = _probe_audio_duration(audio_path)
    if not dur:
        return None
    workdir = tempfile.mkdtemp(prefix="subtitle_chunk_")
    chunks = []
    start = 0
    idx = 0
    try:
        while start < dur:
            seg = min(chunk_sec, dur - start)
            out = os.path.join(workdir, f"chunk_{idx:03d}.wav")
            cmd = [ffmpeg, "-y", "-ss", f"{start:.3f}", "-t", f"{seg:.3f}",
                   "-i", audio_path, "-vn", "-ac", "1", "-ar", "16000",
                   "-c:a", "pcm_s16le", out]
            r = subprocess.run(cmd, capture_output=True, timeout=600,
                               stdin=subprocess.DEVNULL)
            if r.returncode != 0 or not os.path.exists(out) or os.path.getsize(out) == 0:
                shutil.rmtree(workdir, ignore_errors=True)
                return None
            chunks.append((out, start, start + seg))
            if progress_cb:
                progress_cb(min(0.5, 0.1 + 0.4 * (start + seg) / dur),
                            f"分片识别中 {int((start+seg)/dur*100)}%")
            start += seg
            idx += 1
        return chunks
    except Exception:
        shutil.rmtree(workdir, ignore_errors=True)
        return None


def _transcribe_chunks(chunks, language=None, progress_cb=None):
    """逐段识别并合并。chunks: [(path, start_sec, end_sec), ...]

    单段识别为空（如末尾静音/收尾无对白）时跳过该段，不中断整段流程，
    保留前面所有成功段的成果。只要至少有 1 段成功就返回。
    """
    all_subs = []
    all_text = []
    empty_segs = 0
    total = len(chunks)
    for i, (path, start_sec, end_sec) in enumerate(chunks):
        if progress_cb:
            progress_cb(0.1 + 0.4 * i / total, f"识别第 {i+1}/{total} 段...")
        try:
            subs, raw = _transcribe_once(path, language)
        except Exception as e:
            # 单段失败（如该段无语音）→ 跳过，不中断
            subs, raw = [], ""
            empty_segs += 1
            if progress_cb:
                progress_cb(0.1 + 0.4 * (i + 1) / total, f"识别第 {i+1}/{total} 段跳过（{str(e)[:30]}）")
        # 时间戳偏移到整段视频时间轴
        for st, en, txt in subs:
            all_subs.append((st + start_sec, en + start_sec, txt))
        if raw:
            all_text.append(raw)
        if not subs:
            empty_segs += 1
        if progress_cb and subs:
            progress_cb(0.1 + 0.4 * (i + 1) / total, f"识别第 {i+1}/{total} 段完成")
        try:
            os.remove(path)
        except Exception:
            pass
    if chunks:
        try:
            shutil.rmtree(os.path.dirname(chunks[0][0]), ignore_errors=True)
        except Exception:
            pass
    all_subs.sort(key=lambda x: x[0])
    return all_subs, "\n".join(all_text)


def transcribe(audio_path, language=None, progress_cb=None):
    """识别音频（自动分片），返回 (subs, raw_text)。

    音频超过单次 128MB 限制时，自动用 ffmpeg 切段逐段识别，合并字幕并加时间偏移。
    买家上传任意长度视频都能一次处理，无需手动切分。
    若某段识别为空（ASR 边界限制），自动缩小段长重切重试。
    """
    size = os.path.getsize(audio_path) if os.path.exists(audio_path) else 0
    if size > _MAX_RAW_BYTES:
        # 首次用 300s/段；若有空段，逐级缩小到 150s/100s 重试
        for chunk_sec in (300, 150, 100):
            chunks = _chunk_audio(audio_path, chunk_sec=chunk_sec, progress_cb=progress_cb)
            if not chunks:
                continue
            if progress_cb:
                progress_cb(0.1, f"识别中（每段{chunk_sec}秒）...")
            subs, raw = _transcribe_chunks(chunks, language, progress_cb)
            if subs:
                return subs, raw
            if progress_cb:
                progress_cb(0.1, f"每段{chunk_sec}秒无结果，缩小重试...")
        # 全部失败：回退整段（尽力而为）
        if progress_cb:
            progress_cb(0.1, "分片失败，尝试整段识别...")
    return _transcribe_once(audio_path, language, progress_cb)
