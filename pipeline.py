# -*- coding: utf-8 -*-
"""
主流水线：视频/音频 -> 中文字幕.srt
步骤：
  1. 提取音频（有 ffmpeg 则转 16k wav；没有则直接丢原文件给云端）
  2. 阿里云 qwen-audio-asr 语音识别（句子级时间戳）
  3. Google 翻译 泰->中
  4. 输出中文字幕 SRT
"""
import os
import shutil
import subprocess
import sys
import tempfile

import asr
import paths
import translate


def _ffmpeg():
    return paths.ffmpeg_path()


def _ffprobe():
    """定位 ffprobe：优先打包内置，回退系统。"""
    if paths._frozen():
        cand = os.path.join(getattr(sys, "_MEIPASS", ""), "bin", "ffprobe")
        if os.path.exists(cand) and os.access(cand, os.X_OK):
            return cand
    return "ffprobe"


def _has_ffmpeg():
    return _ffmpeg() != "ffmpeg" or shutil.which("ffmpeg") is not None


def probe_duration(path):
    """用 ffprobe 获取音视频时长（秒）；失败返回 None。"""
    if not _has_ffmpeg():
        return None
    try:
        r = subprocess.run(
            [_ffprobe(), "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            capture_output=True, timeout=60,
            stdin=subprocess.DEVNULL,
        )
        if r.returncode == 0:
            return float(r.stdout.decode().strip())
    except Exception:
        pass
    return None


def _extract_audio(input_path, workdir):
    """用 ffmpeg 提取 16k 单声道 wav；失败返回 None。"""
    out = os.path.join(workdir, "audio_16k.wav")
    cmd = [
        _ffmpeg(), "-y", "-i", input_path,
        "-vn", "-ac", "1", "-ar", "16000",
        "-c:a", "pcm_s16le", out,
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=600,
                           stdin=subprocess.DEVNULL)
        if r.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 0:
            return out
    except Exception:
        pass
    return None


def process_video(input_path, out_srt_path, progress_cb=None, engine=None,
                  source_lang="th", target_lang="zh"):
    """
    核心入口：给一个视频/音频文件，输出翻译后的 srt。
    engine: 翻译引擎 'google'/'baidu'，None 用 config 默认。
    source_lang/target_lang: 界面语言码（如 'th'/'zh'），支持所有语言互译。
    返回 (条数, srt内容, usage)
    usage: {"audio_seconds": 识别音频秒数, "text_chars": 翻译字符数}
    """
    if progress_cb:
        progress_cb(0.02, "准备音频...")

    workdir = tempfile.mkdtemp(prefix="subtitle_")
    audio_path = None
    try:
        # 1. 提取音频：优先 ffmpeg，没有则用原文件
        ext = os.path.splitext(input_path)[1].lower()
        audio_like = ext in (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac")
        if not audio_like and _has_ffmpeg():
            if progress_cb:
                progress_cb(0.05, "用 ffmpeg 提取音频...")
            audio_path = _extract_audio(input_path, workdir)

        if audio_path is None:
            # 没有 ffmpeg 或不是音频：直接原文件给云端
            audio_path = input_path
            if progress_cb:
                progress_cb(0.06, "直接上传原文件识别...")

        # 记录识别时长（供成本核算）
        audio_seconds = probe_duration(audio_path) or 0.0

        # 2. ASR
        if progress_cb:
            progress_cb(0.1, "开始语音识别...")
        subs, raw_text = asr.transcribe(audio_path, language=source_lang,
                                        progress_cb=progress_cb)

        if not subs:
            raise RuntimeError("未识别到任何语音，请确认视频里有对白")

        # 翻译字符数 = 源语言文本总长度（供成本核算）
        text_chars = sum(len(t) for _, _, t in subs)

        # 3. 翻译：直接用内存 subs，无需中间临时 srt 文件
        if progress_cb:
            progress_cb(0.5, "开始翻译...")
        translated = translate.translate_subs(
            subs, engine=engine, sl=source_lang, tl=target_lang,
            progress_cb=(lambda p, msg: progress_cb(0.5 + 0.5 * p / max(1, len(subs)), msg)) if progress_cb else None,
        )

        # 4. 组装中文字幕 SRT
        zh_subs = [(st, en, tr) for (st, en, _), tr in zip(subs, translated)]
        srt_content = asr.build_srt(zh_subs)
        with open(out_srt_path, "w", encoding="utf-8") as f:
            f.write(srt_content)

        if progress_cb:
            progress_cb(1.0, f"完成！共 {len(zh_subs)} 条字幕")

        usage = {"audio_seconds": round(audio_seconds, 1), "text_chars": text_chars}
        return len(zh_subs), srt_content, usage

    finally:
        # 清理临时目录
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python pipeline.py <视频文件> [输出.srt]")
        sys.exit(1)
    inp = sys.argv[1]
    outp = sys.argv[2] if len(sys.argv) > 2 else os.path.splitext(inp)[0] + "_zh.srt"
    n, content, usage = process_video(inp, outp, progress_cb=lambda p, m: print(f"  {int(p*100)}% {m}"))
    mins = usage["audio_seconds"] / 60
    print(f"\n完成！输出: {outp} ({n} 条, 识别{mins:.1f}分钟音频, 翻译{usage['text_chars']}字)")
