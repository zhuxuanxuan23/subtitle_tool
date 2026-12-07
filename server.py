# -*- coding: utf-8 -*-
"""
本地服务：拖视频 -> 中文字幕.srt
启动后自动打开浏览器 http://localhost:8000
"""
import os
import threading
import uuid
import webbrowser

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import HTMLResponse, FileResponse
import uvicorn

import pipeline
import license
import asr
import key_secure
import config
import paths

app = FastAPI()

# 任务状态（内存，单机够用）
TASKS = {}


@app.get("/", response_class=HTMLResponse)
def index():
    idx = paths.resource_path("index.html")
    if os.path.exists(idx):
        with open(idx, "r", encoding="utf-8") as f:
            return f.read()
    return "<h1>请创建 index.html</h1>"


@app.get("/api/languages")
def languages():
    """返回语言列表，供界面下拉填充。"""
    return {k: v["name"] for k, v in config.LANGUAGES.items()}


@app.post("/api/subtitle")
async def create_subtitle(file: UploadFile = File(...),
                          engine: str = Form("auto"),
                          source_lang: str = Form("th"),
                          target_lang: str = Form("zh")):
    """接收视频，后台跑流水线，返回 task_id。engine: auto/google/baidu"""
    # 检查余额（至少 1 秒）
    if not license.has_credit(1):
        return {"error": "license", "msg": "无可用额度，请先输入授权码激活"}

    task_id = uuid.uuid4().hex[:12]
    TASKS[task_id] = {"status": "pending", "progress": 0, "msg": "排队中",
                      "srt": None, "error": None, "file": None, "engine": engine,
                      "usage": None}

    # 保存上传文件
    # 保存上传文件（可写数据目录，兼容 PyInstaller 单文件）
    upload_dir = paths.data_path("uploads")
    os.makedirs(upload_dir, exist_ok=True)
    ext = os.path.splitext(file.filename or "video.mp4")[1] or ".mp4"
    src_path = os.path.join(upload_dir, f"{task_id}{ext}")
    with open(src_path, "wb") as f:
        content = await file.read()
        f.write(content)

    TASKS[task_id]["file"] = src_path

    def run():
        TASKS[task_id]["status"] = "running"
        try:
            out_srt = os.path.join(upload_dir, f"{task_id}_zh.srt")
            eng = engine if engine in ("google", "baidu") else None
            # 预估时长：在 ASR 前先拿音频时长，余额不足则提前拒绝（不烧云端费用）
            est_sec = pipeline.probe_duration(src_path) or 0
            if est_sec > 0 and not license.has_credit(est_sec):
                raise RuntimeError(
                    f"余额不足：需 {int(est_sec//60)} 分钟识别，当前仅 {license.get_balance()//60} 分钟，请激活授权码"
                )

            total, srt_content, usage = pipeline.process_video(
                src_path, out_srt,
                engine=eng,
                source_lang=source_lang, target_lang=target_lang,
                progress_cb=lambda p, m: TASKS[task_id].update(
                    progress=p, msg=m),
            )
            TASKS[task_id].update(status="done", progress=1.0,
                                  msg=f"完成！{total} 条字幕",
                                  srt=srt_content, out_srt=out_srt,
                                  usage=usage)
            # 完成后扣减实际识别秒数
            license.consume(int(usage.get("audio_seconds", 0)))
        except Exception as e:
            TASKS[task_id].update(status="error", error=str(e))
        finally:
            # 清理上传的原始文件（防磁盘堆积）
            try:
                if os.path.exists(src_path):
                    os.remove(src_path)
            except Exception:
                pass

    threading.Thread(target=run, daemon=True).start()
    return {"task_id": task_id}


@app.get("/api/status/{task_id}")
def status(task_id: str):
    t = TASKS.get(task_id)
    if not t:
        return {"status": "notfound"}
    return {
        "status": t["status"],
        "progress": t["progress"],
        "msg": t["msg"],
        "error": t["error"],
        "usage": t["usage"],
    }


@app.get("/api/download/{task_id}")
def download(task_id: str):
    t = TASKS.get(task_id)
    if not t or t.get("out_srt") is None or not os.path.exists(t["out_srt"]):
        return {"error": "字幕还未就绪"}
    return FileResponse(t["out_srt"], filename=f"subtitle_{task_id}.srt",
                        media_type="text/plain")


# ============================================================
# 授权码接口
# ============================================================
@app.get("/api/license/status")
def license_status():
    return {"balance_seconds": license.get_balance()}


@app.post("/api/license/activate")
def license_activate(code: str = Form(...)):
    ok, msg = license.activate(code)
    return {"ok": ok, "msg": msg, "balance_seconds": license.get_balance()}


# ============================================================
# 当前账号（只读显示，key 由打包版本内置）
# 注意：只返回脱敏后的密文，绝不返回明文 AK/SK，
# 防止买家打开开发者工具拿到完整密钥。
# ============================================================
@app.get("/api/key/status")
def key_status():
    raw = config.DASHSCOPE_API_KEY
    return {
        "dashscope_key": key_secure.masked_key(),
        "encrypted": raw.startswith("enc:"),
        "stored": bool(raw and not raw.startswith("sk-xxx")),
    }


def main():
    host, port = "127.0.0.1", 8000
    url = f"http://localhost:{port}"
    # 延迟开浏览器，等服务起来
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    print(f"字幕工具已启动: {url}")
    print("关闭窗口或 Ctrl+C 停止")
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
