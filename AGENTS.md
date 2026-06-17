<!-- AGENTS_RULES_START -->
# AGENTS.md — vk-pipeline 项目操作手册

> **项目根目录**：`C:\Users\Mr田\Documents\抖音缓存文件位置\vk-pipeline`  
> **AI 模型**：agnes-2.0-flash（通过本地代理 `http://127.0.0.1:57321/v1` 调用）  
> **沙箱模式**：`danger-full-access`（无文件系统限制，所有操作需极度谨慎）

---

## 一、项目概述

**核心任务**：建立"抖音视频 → 语音转录 → AI 分析 → 知识抽取"自动化管线，输出三种格式知识，用于升级 openclaw、Hermes、Codex。

**技术栈**：Python 3.11 + OpenAI Whisper API + GPT‑4o（通过 agnes‑2.0‑flash 代理）

---

## 二、快速命令

| 命令 | 作用 | 危险级别 |
|------|------|----------|
| `$env:PYTHONPATH="."; python -m src.cli run --input "."` | 运行完整管线 | 安全 |
| `python _simple_export.py` | 从已有元数据导出知识文件 | 安全 |
| `python -m py_compile src/cli.py` | 语法检查 | 安全 |
| `Stop-Process -Name python -Force` | 强制停止管线 | ⚠️ 危险（可能丢失进度） |
| 修改 `.env` 或 `src/config.py` 中的 API 密钥/URL | 更改模型连接 | ⛔ 需用户确认 |
| 删除 `output/` 以外的任何用户文件 | 数据丢失 | ⛔ 绝对禁止 |

---

## 三、架构与目录

```
vk-pipeline/
├── src/
│   ├── extract/          # 视频下载与元数据提取
│   ├── transcribe/       # Whisper 语音转录
│   ├── analyze/          # GPT-4o 分析与知识抽取
│   ├── knowledge/        # 知识导出（format_exporter.py）
│   ├── enhance/          # AI 增强建议
│   ├── utils/            # 工具（json_fix.py）
│   ├── models.py         # 数据模型定义
│   ├── config.py         # 配置管理
│   ├── pipeline.py       # 主管线
│   └── cli.py            # 命令行入口
├── output/               # 所有产出
├── tests/
├── .env
└── requirements.txt
```

---

## 四、项目约定

- **编码**：所有文件 UTF-8，开头加 `# -*- coding: utf-8 -*-`。
- **修改方式**：任何对 `src/` 的修改必须通过独立 `.py` 脚本执行，不得在 PowerShell 内联 Python。
- **管道顺序**：extract → transcribe → analyze → export。
- **知识输出**：每次成功运行后，应生成以下三个文件：
  - `output/knowledge_cards.json`
  - `output/training_data.jsonl`
  - `output/expert_summaries.md`

---

## 五、已知项目故障与修复

1. **JSON 解析错误**：使用 `src/utils/json_fix.py` 的 `safe_json_parse` 替代 `json.loads`，并在 prompt 末尾追加格式要求。
2. **Whisper API 超时**：检查代理 Clash Verge 端口 7890 是否开启全局模式。
3. **参数不匹配**：`run_full_pipeline()` 签名：`video_directories`（列表）、`skip_transcribe`、`skip_analyze`。无 `skip_enhance` 参数。
4. **emoji 导致 GBK 崩溃**：运行前设置 `$env:PYTHONIOENCODING="utf-8"`。


### 架构变更（2026-06-17）
- **CloakBrowser 集成**: 从 urllib 迁移为 CloakBrowser（Playwright 兼容后端）
- **改动文件**: `src/extract/extractor.py`, `src/config.py`, `pyproject.toml`, `.env`
- **配置项**: `.env` 新增 `USE_CLOAK_BROWSER`, `CLOAK_BROWSER_HUMANIZE`, `CLOAK_BROWSER_HEADLESS`, `CLOAK_BROWSER_PROXY`
- **向后兼容**: 本地缓存/JSON 导入模式保持不变
- **安装**: `pip install cloakbrowser`（首次运行自动下载 ~200MB Chromium 二进制）
---

## 六、快速启动（AI 可直接执行）

```powershell
cd "C:\Users\Mr田\Documents\抖音缓存文件位置\vk-pipeline"
$env:PYTHONPATH="."
$env:PYTHONIOENCODING="utf-8"
$env:PYTHONUTF8="1"
python -m src.cli run --input "."
```


---

## 七、Anti-Spiral Rules（防死亡螺旋）

### File Writing
- NEVER use python -c for scripts longer than 3 lines.
- For writing .py files: use base64 encoding or write a bootstrap generator.
- Verify the file exists and has correct size AFTER writing.

### Retry Budget
- Max 3 attempts per approach for any single operation.
- After 3 failures: switch to a fundamentally different method.
- After 5 total failures on the same subtask: STOP, save state, report the blocker.
- NEVER retry quoting/escaping variations more than twice.

### Task Decomposition
- Each major step should be a standalone .py file with its own state persistence.
- Steps communicate via JSON files on disk, not via context window.
- Each step must support resume (skip already-done items).

### Context Hygiene
- Do not paste large file contents into context when a path reference suffices.
- Use head -20 or wc -l instead of cat for large files.
- If context usage exceeds 60% of window, summarize before continuing.

<!-- AGENTS_RULES_END -->
