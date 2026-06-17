# -*- coding: utf-8 -*-
"""直播知识分析：从 stdin 读取 live_transcribe 输出的 JSON 行，
累积到 500 字后调用 src/analyze/analyzer.py 的逻辑提取知识，
增量保存到 output/live_knowledge.jsonl。

用法：
    python live_transcribe.py | python live_analyzer.py
"""
from __future__ import annotations

import json
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from openai import OpenAI
from rich.console import Console

from src.config import get_config
from src.models import TranscriptResult, VideoAnalysis, KnowledgePoint
from src.utils.json_fix import safe_json_parse

console = Console()


class LiveAnalyzer:
    """累积转录文本，达到阈值后调用 GPT 提取知识并增量保存。"""

    KNOWLEDGE_CATEGORIES = {
        "教育": "教育方法、学习技巧、学科知识",
        "职业": "职业规划、就业数据、行业分析",
        "技术": "技术知识、工具使用、开发经验",
        "生活": "生活技巧、消费建议、日常经验",
        "商业": "商业模式、市场分析、创业经验",
        "健康": "健康建议、运动健身、饮食营养",
        "数据": "统计数据、研究结果、调查结果",
        "观点": "主观观点、立场表达、价值判断",
        "方法": "方法论、操作步骤、流程指南",
        "经验": "个人经验、踩坑记录、实战心得",
    }

    def __init__(self, output_path: Optional[str] = None, threshold_words: int = 500):
        self.config = get_config()
        self.client = OpenAI(
            api_key=self.config.openai.api_key,
            base_url=self.config.openai.base_url,
        )

        # 输出路径
        if output_path:
            self.output_path = Path(output_path)
        else:
            self.output_path = Path("output/live_knowledge.jsonl")
        self.output_path.parent.mkdir(parents=True, exist_ok=True)

        self.threshold_words = threshold_words

        # 累积的转录文本
        self.full_text = ""
        self.transcript_count = 0
        self.knowledge_items: List[Dict[str, Any]] = []
        self.knowledge_id_counter = 0
        self.running = True

        # 信号处理
        signal.signal(signal.SIGINT, self._handle_signal)
        signal.signal(signal.SIGTERM, self._handle_signal)

    def _handle_signal(self, signum, frame):
        self.running = False

    def _word_count(self, text: str) -> int:
        return len(text.replace(" ", "").replace("\\n", ""))

    def run(self):
        """主循环：逐行读取 JSONL 转录结果。"""
        console.print("[cyan][live_analyzer] 已启动，等待转录数据...[/cyan]")
        total_transcripts = 0

        while self.running:
            try:
                line = sys.stdin.readline()
                if not line:
                    console.print("[yellow][live_analyzer] stdin 关闭，开始保存...[/yellow]")
                    break
                line = line.strip()
                if not line:
                    continue

                data = json.loads(line)
                if "error" in data:
                    console.print(f"[red][live_analyzer] 转录错误: {data['error']}[/red]")
                    continue

                # 累积转录文本
                text = data.get("full_text", "")
                if text:
                    self.full_text += text + " "
                    total_transcripts += 1
                    word_count = self._word_count(self.full_text)

                    console.print(
                        f"[dim][live_analyzer] 累积 {self.transcript_count + 1} 段转录，"
                        f"总字数: {word_count}/{self.threshold_words}[/dim]"
                    )

                    # 检查是否达到阈值
                    if word_count >= self.threshold_words:
                        self._analyze_and_flush(data)
                else:
                    total_transcripts += 1

            except json.JSONDecodeError as e:
                console.print(f"[red][live_analyzer] JSON 解析错误: {e}[/red]")
            except Exception as e:
                console.print(f"[red][live_analyzer] 处理错误: {e}[/red]")
                time.sleep(1)

        # 剩余文本不足阈值，也保存
        if self.full_text and self._word_count(self.full_text) > 0:
            console.print("[yellow][live_analyzer] 剩余未达阈值文本，保存最后累积...[/yellow]")
            self._analyze_and_flush(None)

        # 保存知识
        self._save_knowledge()
        console.print(f"[bold green][live_analyzer] 完成! 共提取 {len(self.knowledge_items)} 条知识，"
                      f"保存到 {self.output_path}[/bold green]")

    def _analyze_and_flush(self, last_transcript: Optional[Dict[str, Any]]):
        """调用 GPT 从累积文本提取知识，清空缓冲区。"""
        text = self.full_text.strip()
        word_count = self._word_count(text)
        if word_count < 50:
            return  # 太少，跳过

        console.print(f"[bold blue][live_analyzer] 触发分析 ({word_count} 字)，调用 GPT 提取知识...[/bold blue]")

        categories_str = "; ".join(
            f"{k}: {v}" for k, v in self.KNOWLEDGE_CATEGORIES.items()
        )

        prompt = f"""你是一个专业的视频内容知识提取专家。请从以下直播转录文本中提取结构化知识要点。

知识分类（每个知识点必须属于以下之一）:
{categories_str}

转录文本:
{text[:12000]}

请只输出一个 JSON 数组，格式如下:
[
  {{
    "id": "live_001",
    "category": "教育",
    "title": "知识点标题",
    "content": "详细内容描述（2-5句话）",
    "confidence": 0.9,
    "tags": ["标签1", "标签2"],
    "timestamp_hint": "直播中大概的时段位置"
  }}
]

要求:
1. 每个知识点要具体、有信息量，避免空泛描述
2. confidence 在 0.5-1.0 之间
3. tags 包含 2-5 个关键词
4. 只输出 JSON 数组，不要其他内容"""

        try:
            response = self.client.chat.completions.create(
                model=self.config.openai.model,
                messages=[
                    {"role": "system", "content": "You are a precise JSON output engine for knowledge extraction."},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=2000,
                temperature=0.3,
            )

            response_text = response.choices[0].message.content or ""
            knowledge_list = safe_json_parse(response_text)

            if isinstance(knowledge_list, list):
                for item in knowledge_list:
                    if isinstance(item, dict):
                        self.knowledge_id_counter += 1
                        item.setdefault("id", f"live_{self.knowledge_id_counter:04d}")
                        item.setdefault("category", "观点")
                        item.setdefault("confidence", 0.7)
                        item.setdefault("tags", [])
                        item.setdefault("source_type", "live_stream")
                        self.knowledge_items.append(item)
                        console.print(f"  [green]+ 提取: [{item.get('category', '?')}] {item.get('title', '?')}[/green]")

            self.full_text = ""
            self.transcript_count = 0

        except Exception as e:
            console.print(f"  [red]知识提取失败: {e}[/red]")

    def _save_knowledge(self):
        """将累积的知识增量保存到 JSONL 文件。"""
        if not self.knowledge_items:
            console.print("[yellow][live_analyzer] 没有知识需要保存[/yellow]")
            return

        # 追加写入
        with open(self.output_path, "a", encoding="utf-8") as f:
            for item in self.knowledge_items:
                item["saved_at"] = datetime.now(timezone.utc).isoformat()
                f.write(json.dumps(item, ensure_ascii=False) + "\\n")

        console.print(f"[green][live_analyzer] 新增 {len(self.knowledge_items)} 条知识到 {self.output_path}[/green]")
        self.knowledge_items.clear()


def main():
    output_path = None
    threshold = 500
    # 支持命令行参数
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--output" and i + 1 < len(args):
            output_path = args[i + 1]
            i += 2
        elif args[i] == "--threshold" and i + 1 < len(args):
            threshold = int(args[i + 1])
            i += 2
        else:
            i += 1

    analyzer = LiveAnalyzer(output_path=output_path, threshold_words=threshold)
    analyzer.run()


if __name__ == "__main__":
    main()
