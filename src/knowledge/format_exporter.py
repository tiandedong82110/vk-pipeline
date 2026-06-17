# ============================================
# vk-pipeline - 知识导出模块
# 将分析结果和知识点导出为结构化卡片、微调数据、专家摘要
# ============================================
from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from rich.console import Console

from src.models import KnowledgePoint, VideoAnalysis

console = Console()


class FormatExporter:
    """
    将 VideoAnalysis 和 KnowledgePoint 对象导出为三种格式：
    1. knowledge_cards.json - 结构化知识卡片
    2. training_data.jsonl - 微调格式（user 问句自动生成）
    3. expert_summaries.md - 按标签归类的精炼要点
    """

    def __init__(self, output_dir='output'):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def export(self, analyses, knowledge_points=None):
        """统一入口：接收 analyses + 可选的扁平知识点列表，输出三个文件。"""
        if not analyses and not knowledge_points:
            console.print("[yellow]输入为空，跳过导出，生成空文件[/yellow]")
            self._export_empty()
            return {
                'cards': self.output_dir / 'knowledge_cards.json',
                'training': self.output_dir / 'training_data.jsonl',
                'summaries': self.output_dir / 'expert_summaries.md',
            }

        if not analyses and knowledge_points:
            console.print("[yellow]未提供 VideoAnalysis，仅从 KnowledgePoint 列表导出[/yellow]")
            points = knowledge_points
        else:
            points = knowledge_points or []
            for a in analyses:  # a is VideoAnalysis
                if hasattr(a, "knowledge_points") and a.knowledge_points:
                    points.extend(a.knowledge_points)

        console.print(f'[blue]导出 ' + str(len(points)) + ' 个知识点到 ' + str(self.output_dir) + '[/blue]')

        paths = {}
        paths['cards'] = self.export_knowledge_cards(points)
        paths['training'] = self.export_training_data(points)
        paths['summaries'] = self.export_expert_summaries(points)
        return paths

    def export_knowledge_cards(self, points):
        """生成 output/knowledge_cards.json"""
        cards = []
        for kp in points:
            card = {
                'id': str(uuid.uuid5(uuid.NAMESPACE_DNS, kp.id)),
                'title': kp.title,
                'category': kp.category,
                'tags': kp.tags if kp.tags else [kp.category],
                'content': kp.content,
                'source_video_id': kp.source_video,
                'confidence': round(kp.confidence, 4),
                'related_points': kp.related_points,
                'created_at': datetime.now().isoformat(timespec='seconds'),
            }
            cards.append(card)

        out = self.output_dir / 'knowledge_cards.json'
        with open(out, 'w', encoding='utf-8') as f:
            json.dump(cards, f, ensure_ascii=False, indent=2)
        console.print(f'  [green]知识卡片: ' + str(out) + ' (' + str(len(cards)) + ' 张)[/green]')
        return out

    def _generate_user_question(self, title, category):
        """从知识点标题自动生成 user 问句"""
        return '关于' + category + '中的' + chr(34) + title + chr(34) + '，能详细解释一下吗？'


    def export_training_data(self, points):
        """生成 output/training_data.jsonl"""
        out = self.output_dir / 'training_data.jsonl'
        with open(out, 'w', encoding='utf-8') as f:
            for kp in points:
                sample = {
                    'id': str(uuid.uuid5(uuid.NAMESPACE_DNS, kp.id + ':training')),
                    'messages': [
                        {
                            'role': 'user',
                            'content': self._generate_user_question(kp.title, kp.category),
                        },
                        {
                            'role': 'assistant',
                            'content': self._format_assistant_response(kp),
                        },
                    ],
                    'metadata': {
                        'category': kp.category,
                        'source_video': kp.source_video,
                        'confidence': kp.confidence,
                        'tags': kp.tags,
                    },
                }
                f.write(json.dumps(sample, ensure_ascii=False) + chr(10))
        console.print(f'  [green]微调数据: ' + str(out) + ' (' + str(len(points)) + ' 条)[/green]')
        return out

    def _format_assistant_response(self, kp):
        """将知识点格式化为 assistant 回复"""
        parts = ['**' + kp.title + '**（' + kp.category + '）']
        if kp.tags:
            parts.append('标签：' + ', '.join(kp.tags))
        parts.append('')
        parts.append(kp.content)
        if kp.related_points:
            parts.append('')
            parts.append('相关知识点：' + ', '.join(kp.related_points))
        if kp.confidence > 0:
            parts.append('')
            parts.append('置信度：' + str(round(kp.confidence * 100, 1)) + '%')
        parts.append('')
        parts.append('来源：' + kp.source_video)
        return chr(10).join(parts)

    def export_expert_summaries(self, points):
        """生成 output/expert_summaries.md - 按标签归类"""
        by_category = {}
        for kp in points:
            by_category.setdefault(kp.category, []).append(kp)

        out = self.output_dir / 'expert_summaries.md'
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        lines = [
            '# 专家知识摘要',
            '',
            '*生成时间：' + now + '*',
            '*知识点总数：' + str(len(points)) + '*',
            '*涵盖类别：' + str(len(by_category)) + ' 个*',
            '',
            '---',
            '',
        ]

        for category, kps in sorted(by_category.items()):
            lines.append('## ' + category + '（' + str(len(kps)) + ' 个知识点）')
            lines.append('')
            for i, kp in enumerate(kps, 1):
                lines.append('### ' + str(i) + '. ' + kp.title)
                lines.append('')
                if kp.tags:
                    lines.append('**标签**：' + ', '.join(kp.tags))
                lines.append(kp.content)
                if kp.related_points:
                    lines.append('')
                    lines.append('**相关知识点**：' + ', '.join(kp.related_points))
                if kp.confidence > 0:
                    lines.append('')
                    lines.append('**置信度**：' + str(round(kp.confidence * 100, 1)) + '%')
                lines.append('')
                lines.append('*来源：' + kp.source_video + '*')
                lines.append('')
            lines.append('---')
            lines.append('')

        with open(out, 'w', encoding='utf-8') as f:
            f.write(chr(10).join(lines))
        console.print(f'  [green]专家摘要: ' + str(out) + ' (' + str(len(points)) + ' 条)[/green]')
        return out

    def _export_empty(self):
        """输入为空时生成空文件，避免下游崩溃"""
        (self.output_dir / 'knowledge_cards.json').write_text('[]', encoding='utf-8')
        (self.output_dir / 'training_data.jsonl').write_text('', encoding='utf-8')
        (self.output_dir / 'expert_summaries.md').write_text(
            '# 专家知识摘要' + chr(10) + chr(10) + '*无数据*' + chr(10), encoding='utf-8'
        )
        console.print('  [yellow]已生成空输出文件[/yellow]')
