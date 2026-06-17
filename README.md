# vk-pipeline — 视频知识提取管线

> 从抖音视频/快手直播回放中提取知识，反哺 AI 模型升级

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## 概述

vk-pipeline 是一个端到端的视频知识提取流水线，支持从抖音短视频和快手直播回放中自动提取语音转录、AI 分析、知识图谱构建和模型增强数据生成。

`
视频/回放 → 语音转录 → 文案清洗 → AI 分析 → 知识图谱 → AI 模型增强
           (Whisper)  (正则)   (LLM)    (JSON)    (Markdown/JSON)
`

### 功能特性

- **视频元信息提取** — 支持抖音 API 和本地缓存两种模式
- **语音转录** — 本地 Whisper（faster-whisper）和 OpenAI API 双引擎
- **AI 深度分析** — 多维度知识抽取（知识点、事实数据、观点看法、实用技巧等）
- **知识图谱构建** — 节点关系提取与可视化报告
- **模型增强数据** — 生成 QA 对、事实数据、领域知识等 fine-tuning 格式数据
- **快手直播回放处理** — 新增直播回放 m3u8 捕获、音频提取、高光检测和知识提取
- **元数据过滤** — 基于时长、标题黑名单等规则的智能过滤
- **限流保护** — 所有 API 请求均支持重试和速率控制

## 项目结构

`
vk-pipeline/
├── pyproject.toml          # 项目配置（setuptools + ruff）
├── .env                    # 环境变量配置（API Key、模型选择）
├── .env.example            # 环境变量模板
├── .gitignore
├── README.md
├── src/
│   ├── cli.py              # 命令行接口（status/list-videos/search/run）
│   ├── config.py           # 配置管理（.env 加载、参数校验）
│   ├── models.py           # 数据模型（Pydantic 定义）
│   ├── pipeline.py         # 流水线编排器（阶段调度、状态管理）
│   ├── extract/
│   │   └── extractor.py    # 视频元信息提取器（API + 本地缓存）
│   ├── transcribe/
│   │   └── transcriber.py  # 语音转录器（Whisper 本地 / OpenAI API）
│   ├── analyze/
│   │   └── analyzer.py     # AI 分析 & 多维权知识抽取
│   ├── knowledge/
│   │   ├── graph_builder.py  # 知识图谱构建（节点 + 关系）
│   │   └── format_exporter.py # 多格式导出（JSON / Markdown）
│   ├── enhance/
│   │   └── enhancer.py     # AI 模型增强数据生成（QA/事实/技巧/偏见）
│   ├── ingest/
│   │   └── metadata_filter.py # 元数据过滤（时长/标题/黑名单）
│   ├── live/
│   │   ├── live_transcribe.py   # 直播回放音频提取与转录
│   │   └── live_analyzer.py     # 直播回放高光检测与知识提取
│   └── utils/
│       └── json_fix.py       # JSON 格式修复工具
├── tests/                  # 单元测试
├── output/                 # 输出目录
│   ├── raw/               # 原始视频元信息
│   ├── transcripts/       # 语音转录结果
│   ├── analysis/          # AI 分析结果
│   ├── knowledge_graph/   # 知识图谱（JSON + Markdown）
│   ├── enhanced/          # AI 增强数据
│   ├── expert_summaries.md   # 专家摘要汇总
│   ├── knowledge_cards.json  # 知识卡片
│   ├── training_data.jsonl   # 训练数据（JSONL 格式）
│   └── replay_knowledge.json # 直播回放知识提取结果
└── README.md
`

## 安装

### 前置条件

- Python 3.11+
- FFmpeg（用于音频处理）

### 安装步骤

`ash
# 进入项目目录
cd vk-pipeline

# 安装项目依赖
pip install -e ".[dev]"

# 安装 Whisper（可选，用于本地转录）
pip install faster-whisper

# 确保 FFmpeg 已安装
# Windows: choco install ffmpeg 或从 https://ffmpeg.org/ 下载
# macOS: brew install ffmpeg
# Linux: sudo apt install ffmpeg
`

## 配置

`ash
# 复制并编辑配置
cp .env.example .env
`

编辑 .env 文件：

`env
# OpenAI / 兼容 API 配置
OPENAI_API_KEY=sk-your-key-here
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini

# Whisper 配置（本地转录）
WHISPER_MODEL=small          # tiny, base, small, medium
WHISPER_DEVICE=cuda          # cuda, cpu

# 快手直播回放处理
KUAISHOU_PROFILE_URL=https://live.kuaishou.com/profile/3xxim43c9shxzei
CDP_ENDPOINT=http://127.0.0.1:9222
`

## 使用

### 快速开始

`ash
# 查看 Pipeline 状态
python -m src.cli status

# 列出视频目录
python -m src.cli list-videos --directory ./阿良说升学_视频

# 搜索抖音视频
python -m src.cli search --keyword "阿良说升学" --author "阿良说升学"

# 完整 Pipeline（从本地视频）
python -m src.cli run --videos ./阿良说升学_视频

# 完整 Pipeline（搜索 + 处理）
python -m src.cli run --keywords "阿良说升学" --author "阿良说升学"

# 分步执行
python -m src.cli transcribe --video ./test.mp4
python -m src.cli analyze --transcript ./transcripts/test.json
python -m src.cli graph --output ./output/knowledge_graph/
python -m src.cli enhance
`

### 跳过特定阶段

`ash
# 跳过转录，直接分析已有数据
python -m src.cli run --videos ./视频目录 --skip-transcribe

# 跳过增强，只做到知识图谱
python -m src.cli run --videos ./视频目录 --skip-enhance
`

### 快手直播回放处理

`ash
# 启动 Edge 浏览器（启用远程调试）
# chrome.exe --remote-debugging-port=9222

# 运行直播回放知识提取
python _extract_ks_replay.py

# 或使用独立管线
python _standalone_pipeline.py
`

## 输出说明

### 知识图谱 (knowledge_graph/)

| 文件 | 说明 |
|------|------|
| knowledge_graph.json | 节点和关系数据 |
| knowledge_graph.md | 人类可读的知识图谱报告 |

### AI 增强数据 (enhanced/)

| 文件 | 说明 |
|------|------|
| qa_pairs.json | 生成的问答对 |
| acts.json | 提取的事实数据 |
| 	ips.json | 实用技巧汇总 |
| iases.json | 偏见分析 |
| domain_knowledge.json | 按领域知识汇总 |
| enhancement_report.md | 增强报告 |

### 训练数据

| 文件 | 说明 |
|------|------|
| 	raining_data.jsonl | JSONL 格式训练数据（可直接用于 fine-tuning） |
| knowledge_cards.json | 知识卡片集合 |
| expert_summaries.md | 专家级内容摘要 |

### 直播回放

| 文件 | 说明 |
|------|------|
| eplay_knowledge.json | 回放高光片段和知识点 |
| eplay_summary.md | 回放内容摘要 |

## 分析维度

| 维度 | 说明 |
|------|------|
| 内容摘要 | AI 生成的内容概述 |
| 知识点 | 结构化知识条目，带分类和置信度 |
| 关键话题 | 视频核心话题标签 |
| 事实数据 | 可验证的数据和事实 |
| 观点看法 | 博主主观观点 |
| 实用技巧 | 可操作的建议 |
| 错误纠正 | 错误信息标注 |
| AI 增强建议 | 面向模型升级的具体建议 |
| 情感分析 | 内容情感倾向 |
| 目标受众 | 视频目标人群 |

## 限流保护

- 所有 API 请求均有重试机制（指数退避）
- 请求间隔默认 1 秒（可在 .env 中调整）
- 支持最大重试次数限制
- 本地转录无速率限制

## 技术栈

- **语音识别**: faster-whisper / OpenAI Whisper API
- **AI 分析**: OpenAI Compatible API（支持 GPT-4o、agnes 系列等）
- **数据模型**: Pydantic v2
- **CLI**: 自定义命令行框架
- **格式化**: Ruff

## License

MIT