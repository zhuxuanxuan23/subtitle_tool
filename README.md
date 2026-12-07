# 中文字幕生成工具（subtitle_tool）

一个本地 Web 工具：**拖入视频 → 自动识别语音 → 翻译 → 生成中文字幕（SRT）**。

后端用 FastAPI + uvicorn 跑本地服务，前端是单页 `index.html`，核心流水线由 `pipeline.py` 驱动：提取音频 → 阿里云百炼 ASR 语音识别 → 翻译 → 输出 SRT。

商业化模式：**按"识别时长"卖授权码额度**，买家先激活授权码获得秒数额度，每处理一个视频就扣减实际识别的音频秒数。

---

## 一、目录结构

```
subtitle_tool/
├── server.py          # HTTP 服务入口（FastAPI + uvicorn，127.0.0.1:8000）
├── index.html         # 前端单页界面
├── pipeline.py        # 核心流水线：视频/音频 -> 中文字幕.srt
├── asr.py             # 阿里云百炼 qwen-audio-3.0-asr-flash 语音识别（REST 直调）
├── translate.py       # 翻译引擎（google / baidu，自动降级）
├── license.py         # 授权码验证 + 本地余额扣费
├── make_license.py    # 卖家侧：批量生成授权码
├── key_secure.py      # 子账号 AK/SK 加密存储
├── config.py          # 全局配置（API Key、模型名、语言、密钥）
├── paths.py           # 路径适配（兼容 PyInstaller 单文件打包）
├── build.py           # 卖家侧：源码打包（卖源码场景）
├── build_exe.py       # 卖家侧：macOS 单文件成品打包（卖可执行文件）
├── create_ram_users.py# 卖家侧：批量创建阿里云 RAM 子账号
├── ffmpeg_bin/        # 内置 ffmpeg / ffprobe（打包进成品）
├── 启动.command       # macOS 启动器
├── 启动.bat           # Windows 启动器
└── dist/              # 打包产物输出目录
```

---

## 二、快速开始（开发 / 本地运行）

### 2.1 依赖准备

```bash
# 建议用虚拟环境
python3 -m venv .venv
source .venv/bin/activate
pip install fastapi uvicorn dashscope requests python-multipart
```

> 说明：`asr.py` 实际是纯 `requests` REST 直调，`dashscope` SDK 并非必需，但启动脚本仍会安装它（冗余但无害）。

### 2.2 配置 API Key

编辑 `config.py`，把 `DASHSCOPE_API_KEY` 换成你的阿里云百炼 API-KEY：

```python
DASHSCOPE_API_KEY = "sk-ws-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
```

- **模型**：`qwen-audio-3.0-asr-flash`（`qwen-audio-asr` 已废弃）
- **业务空间域名**：`https://ws-3m9ipxy50apb9xfy.cn-beijing.maas.aliyuncs.com`

> 如需接入百度翻译，还需在 `config.py` 填入 `BAIDU_APPID` / `BAIDU_SECRET_KEY`。

### 2.3 启动服务

```bash
python server.py
```

启动后**自动打开浏览器** `http://localhost:8000`（延迟 1.2 秒）。关闭终端窗口或按 `Ctrl+C` 停止。

> 服务只绑定 `127.0.0.1`，不对外暴露，仅本机可访问。

### 2.4 单独测试流水线（不走 Web 界面）

```bash
python pipeline.py <视频文件> [输出.srt]
# 例：
python pipeline.py test.mp4 test_zh.srt
```

默认输出 `<视频名>_zh.srt`，运行时会打印进度百分比。

---

## 三、界面使用（买家视角）

打开 `http://localhost:8000` 后，页面从上到下：

1. **当前账号**：显示绑定的百炼 API Key（脱敏），说明"本工具已绑定专用子账号，无需配置"。
2. **剩余额度**：显示剩余分钟数。
3. **授权码输入**：输入 `SUB-XXXX-...` 码 → 点"激活"，成功后额度累加。
4. **拖放/点击上传区**：支持拖拽或点击选择（`video/*, audio/*`）。
5. **源语言 / 目标语言**：下拉选择，默认 **泰语 → 中文**；中间 `⇄` 按钮可交换。
6. **翻译引擎**：`自动（Google→百度降级）/ Google / 百度`，默认自动。
7. **开始生成字幕**：点击后每 1.5 秒轮询进度条。
8. **结果区**：成功后出现"⬇️ 下载中文字幕 (.srt)"链接，并显示本次消耗（识别音频 X 分钟 · 翻译 Y 字）。

**完整流程**：上传视频 → 选语言/引擎 → 点"开始生成字幕" → 等待进度条走完 → 点击下载 SRT。

---

## 四、HTTP API

服务端口 `127.0.0.1:8000`，全部路由如下：

| 方法 | 路径 | 用途 |
|------|------|------|
| GET  | `/` | 返回前端页面 `index.html` |
| GET  | `/api/languages` | 返回语言列表 `{key: 中文名}` |
| POST | `/api/subtitle` | 接收视频（multipart），后台跑流水线，返回 `task_id` |
| GET  | `/api/status/{task_id}` | 轮询任务状态 `{status, progress, msg, error, usage}` |
| GET  | `/api/download/{task_id}` | 下载生成的 SRT |
| GET  | `/api/license/status` | 返回 `{balance_seconds}` 剩余额度 |
| POST | `/api/license/activate` | 激活授权码，`Form(code)`，返回 `{ok, msg, balance_seconds}` |
| GET  | `/api/key/status` | 返回脱敏后的 key（绝不返回明文 AK/SK） |

### `/api/subtitle` 请求参数（multipart）

- `file`：视频/音频文件
- `engine`：`auto` / `google` / `baidu`
- `source_lang`：源语言码（如 `th`）
- `target_lang`：目标语言码（如 `zh`）

后端流程：检查额度 → 生成 `task_id` → 保存上传文件 → 后台线程跑 `pipeline.process_video` → 预估时长，余额不足提前拒绝（不烧云端费用）→ 完成扣减实际识别秒数 → 清理上传文件。

---

## 五、流水线原理（pipeline.py）

`process_video(input_path, out_srt_path, progress_cb, engine, source_lang, target_lang)` 返回 `(条数, srt内容, usage)`，其中：

```python
usage = {
    "audio_seconds": 识别音频秒数,   # round 1 位
    "text_chars":    翻译源文本总字数,
}
```

完整步骤：

1. **准备**：建临时目录，进度 `0.02`。
2. **提取音频**：纯音频（`.mp3/.wav/.m4a/.aac/.ogg/.flac`）直接用原文件；否则有 ffmpeg 则转 **16k 单声道 pcm_s16le wav**（`ffmpeg -i input -vn -ac 1 -ar 16000 -c:a pcm_s16le`）；没有 ffmpeg 则直接丢原文件给云端。
3. **记时长**：`ffprobe` 取秒数，供成本核算。
4. **ASR**：`asr.transcribe(audio, language=source_lang)`。无语音则抛 `RuntimeError("未识别到任何语音...")`。
5. **翻译**：`translate.translate_subs(...)`，直接操作内存 subs，进度映射到 `0.5~1.0`。
6. **组装输出**：生成 SRT 并写盘。
7. **清理**：删除临时目录。

### asr.py 要点

- **REST 直调**（requests），endpoint：`{ASR_BASE_URL}/api/v1/services/aigc/multimodal-generation/generation`。
- 返回 `sentence.words` 逐词时间戳，`_group_words()` 按**静音间隔 1.2s / 最大句长 8s** 断句。
- **自动分片**：音频 > 80MB（base64 后约 107MB，低于 128MB 上限）时用 ffmpeg 切段（默认 300s/段，失败则缩到 150/100s），逐段识别合并，支持 1-2 小时长视频。

### translate.py 要点

- **google**：免费接口，无需 key，需能访问 `googleapis`（可能被墙）；自动探测代理（`127.0.0.1:7890/1080`），429 限流退避重试。
- **baidu**：需 `BAIDU_APPID/BAIDU_SECRET_KEY`，签名 `md5(appid+q+salt+secret)`，逐条翻译。
- 统一入口 `translate_batch(texts, engine, sl, tl, fallback="google")`，**主引擎失败自动降级**。

---

## 六、授权码机制（license.py）

卖的是**识别时长额度（秒）**。

- **授权码格式**：`SUB-XXXX-XXXX-...`，内容是 `base32(json({"s":秒数,"t":备注}) + "." + HMAC签名前16hex)`，签名密钥 `config.LICENSE_SECRET`。
- **买家激活**：`activate(code)` 验签 → 累加到本地余额 → 写 `license.json`（带 HMAC 签名，防改数字）。
- **扣费**：任务完成后 `consume(实际识别秒数)`；提交时和预估时长时检查 `has_credit()`。

> ⚠️ 安全边界：本地文件可被改，**防君子不防小人**，闲鱼个人卖家够用。

### 生成授权码（卖家）

```bash
python make_license.py --minutes 30 --count 10
python make_license.py --minutes 60 --count 1 --tag 客户A
```

每个码打印为 `SUB-XXXX-...`。改 `config.LICENSE_SECRET` 后旧码全部失效。

---

## 七、打包（卖家侧）

### 7.1 macOS 单文件成品（卖可执行文件，推荐）

```bash
python build_exe.py --user 张三 --key <买家百炼API-KEY sk-ws-xxx>
```

输出：`dist/张三_字幕工具/字幕工具`（**单文件可执行，macOS**）。

买家**双击"字幕工具"即用**：内置 Python + 全部依赖 + ffmpeg，无需装任何东西；源码编译成二进制，买家看不到 `.py` 也看不到解密逻辑和 key。

### 7.2 源码打包（卖源码场景）

```bash
python build.py --user 张三 --key <明文AccessKeySecret>
```

输出：`dist/张三_字幕工具/`（纯 `.py` 源码文件夹）。买家需装 Python + 依赖。

> 两种方式都会把 key 用 `key_secure.encrypt()` 加密后写入 config，**不落盘明文**。

### 7.3 批量创建 RAM 子账号（卖家）

```bash
python3 create_ram_users.py --count 10 [--prefix buyer] [--out ram_accounts.csv]
```

- 为每个买家建一个阿里云 RAM 子账号，只授权 `AliyunDashscopeFullAccess`（ASR 用），并生成 AccessKey。
- 输出 CSV：`用户名, AccessKeyId, AccessKeySecret`（**含密钥，务必保管，用完可删**）。
- 依赖 aliyun CLI 已配置（`~/.aliyun/config.json`）。

**卖家完整流程串联**：

```
create_ram_users.py 生成子账号 CSV
   → 取某买家的 AccessKeySecret
   → build_exe.py --user X --key <该买家AK>  打包专属版本（key 加密内置）
   → make_license.py --minutes N --count M  生成授权码
   → 把成品 + 授权码发给买家
```

---

## 八、配置项（config.py）

| 配置 | 默认值 | 说明 |
|------|--------|------|
| `DASHSCOPE_API_KEY` | 占位 | 百炼 API-KEY（打包时加密注入） |
| `ASR_MODEL` | `qwen-audio-3.0-asr-flash` | ASR 模型（旧的已废弃） |
| `ASR_BASE_URL` | 业务空间域名 | 百炼业务空间专属域名 |
| `ASR_TIMEOUT` | `300` | 识别超时（秒） |
| `SOURCE_LANG` / `TARGET_LANG` | `th` / `zh` | 默认泰→中 |
| `TRANSLATE_ENGINE` | `google` | 默认翻译引擎 |
| `BAIDU_APPID` / `BAIDU_SECRET_KEY` | — | 百度翻译开放平台 |
| `LICENSE_SECRET` | 占位 | 授权码签名密钥（卖家改） |
| `KEY_MASTER_SECRET` | 占位 | AK/SK 加密主密钥（卖家改） |

支持语言：`auto/zh/en/th/ja/ko/fr/de/es/ru/vi/id/ms/ar`，每种含 `{name, google, baidu, asr}` 三种码。

---

## 九、注意事项

- **服务只绑本机** `127.0.0.1:8000`，不对外暴露。
- **长视频**：ASR 会自动分片，支持 1-2 小时，但识别超时设为 300 秒，过长需调大 `ASR_TIMEOUT`。
- **无对白/纯音乐**：会报"未识别到任何语音"。
- **额度不足**：提交时或预估时长时提前拒绝，不烧云端费用。
- **macOS 成品**：双击运行即可，首次约 1-2 分钟内置依赖启动。
- **源码版**：双击 `启动.command`（macOS）或 `启动.bat`（Windows），自动检查/安装依赖并启动。
