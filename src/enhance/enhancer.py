# ============================================
# vk-pipeline - AI 模型增强模块
# 将提取的知识转化为 AI 模型可学习的增强数据
# ============================================
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from rich.console import Console

from src.config import get_config
from src.models import VideoAnalysis, KnowledgePoint, KnowledgeGraph

console = Console()


class ModelEnhancer:
    """
    AI 模型增强器
    
    功能:
    1. 生成训练数据 - 将知识点转为 QA 对、事实陈述
    2. 构建知识清单 - 按领域整理知识条目
    3. 偏见分析 - 检测内容中的偏见模式
    4. 增强报告 - 生成面向 AI 模型改进的报告
    
    输出格式:
    - enhanced/ 目录: JSON 增强数据
    - enhanced/ 目录: Markdown 增强报告
    
    借鉴项目:
    - OpenAI fine-tuning data format
    - Anthropic training data patterns
    - RAG knowledge base construction
    """
    
    def __init__(self):
        self.config = get_config()
    
    def enhance(
        self,
        analyses: List[VideoAnalysis],
        graph: KnowledgeGraph,
    ) -> Dict[str, Any]:
        """
        生成 AI 增强数据
        
        输出:
        1. qa_pairs.json - 问答对
        2. facts.json - 事实数据
        3. tips.json - 实用技巧
        4. biases.json - 偏见分析
        5. enhancement_report.md - 增强报告
        6. domain_knowledge.json - 按领域知识汇总
        """
        console.print("[blue]生成 AI 增强数据...[/blue]")
        
        output_dir = self.config.output.enhanced_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # 1. QA 对生成
        qa_pairs = self._generate_qa_pairs(analyses)
        self._save_json(output_dir / "qa_pairs.json", {
            "version": "0.1.0",
            "total": len(qa_pairs),
            "pairs": qa_pairs,
        })
        
        # 2. 事实数据提取
        facts = self._extract_facts(analyses)
        self._save_json(output_dir / "facts.json", {
            "version": "0.1.0",
            "total": len(facts),
            "facts": facts,
        })
        
        # 3. 实用技巧提取
        tips = self._extract_tips(analyses)
        self._save_json(output_dir / "tips.json", {
            "version": "0.1.0",
            "total": len(tips),
            "tips": tips,
        })
        
        # 4. 偏见分析
        biases = self._analyze_biases(analyses)
        self._save_json(output_dir / "biases.json", {
            "version": "0.1.0",
            "total": len(biases),
            "biases": biases,
        })
        
        # 5. 按领域知识汇总
        domain_knowledge = self._summarize_by_domain(analyses)
        self._save_json(output_dir / "domain_knowledge.json", {
            "version": "0.1.0",
            "domains": domain_knowledge,
        })
        
        # 6. 增强报告
        report_path = output_dir / "enhancement_report.md"
        self._generate_enhancement_report(
            analyses, graph, qa_pairs, facts, biases, domain_knowledge, report_path
        )
        
        console.print(f"  [green]增强数据已保存到: {output_dir}[/green]")
        
        return {
            "qa_pairs": len(qa_pairs),
            "facts": len(facts),
            "tips": len(tips),
            "biases": len(biases),
            "domains": len(domain_knowledge),
        }
    
    def _generate_qa_pairs(self, analyses: List[VideoAnalysis]) -> List[Dict[str, str]]:
        """从知识点生成问答对"""
        pairs = []
        
        for analysis in analyses:
            for kp in analysis.knowledge_points:
                # 问题模板
                question_templates = [
                    f"{kp.title} 是什么意思？",
                    f"关于 {kp.title}，有什么关键信息？",
                    f"{kp.category} 领域中，{kp.title} 的要点是什么？",
                ]
                
                for q in question_templates:
                    pairs.append({
                        "question": q,
                        "answer": f"{kp.content}\n\n补充: {kp.title}",
                        "source_video": analysis.video_id,
                        "source_knowledge_id": kp.id,
                        "category": kp.category,
                        "confidence": kp.confidence,
                    })
            
            # 从实用技巧生成问答
            for tip in analysis.practical_tips:
                pairs.append({
                    "question": f"有什么关于 {analysis.key_topics[0] if analysis.key_topics else '这个话题'} 的实用建议？",
                    "answer": tip,
                    "source_video": analysis.video_id,
                    "category": "实用建议",
                    "confidence": 0.7,
                })
            
            # 从事实数据生成问答
            for fact in analysis.facts_and_data:
                pairs.append({
                    "question": f"关于 {analysis.key_topics[0] if analysis.key_topics else '这个话题'} 有哪些事实数据？",
                    "answer": fact,
                    "source_video": analysis.video_id,
                    "category": "事实数据",
                    "confidence": 0.9,
                })
        
        console.print(f"  [green]生成 {len(pairs)} 个 QA 对[/green]")
        return pairs
    
    def _extract_facts(self, analyses: List[VideoAnalysis]) -> List[Dict[str, Any]]:
        """提取所有事实数据"""
        facts = []
        
        for analysis in analyses:
            for fact in analysis.facts_and_data:
                facts.append({
                    "fact": fact,
                    "source_video": analysis.video_id,
                    "source_summary": analysis.summary[:200],
                    "category": analysis.key_topics[0] if analysis.key_topics else "其他",
                    "sentiment": analysis.sentiment,
                })
            
            # 也包含知识点中的事实
            for kp in analysis.knowledge_points:
                if kp.category in ("数据", "教育", "职业", "技术"):
                    facts.append({
                        "fact": f"{kp.title}: {kp.content}",
                        "source_video": analysis.video_id,
                        "source_knowledge_id": kp.id,
                        "category": kp.category,
                        "confidence": kp.confidence,
                    })
        
        # 去重
        seen = set()
        unique_facts = []
        for f in facts:
            key = f["fact"][:50]
            if key not in seen:
                seen.add(key)
                unique_facts.append(f)
        
        console.print(f"  [green]提取 {len(unique_facts)} 个事实条目[/green]")
        return unique_facts
    
    def _extract_tips(self, analyses: List[VideoAnalysis]) -> List[Dict[str, Any]]:
        """提取所有实用技巧"""
        tips = []
        
        for analysis in analyses:
            for tip in analysis.practical_tips:
                tips.append({
                    "tip": tip,
                    "source_video": analysis.video_id,
                    "category": analysis.key_topics[0] if analysis.key_topics else "其他",
                    "target_audience": analysis.target_audience,
                })
            
            for kp in analysis.knowledge_points:
                if kp.category in ("方法", "教育", "技术", "生活"):
                    tips.append({
                        "tip": f"{kp.title}: {kp.content}",
                        "source_video": analysis.video_id,
                        "source_knowledge_id": kp.id,
                        "category": kp.category,
                    })
        
        return tips
    
    def _analyze_biases(self, analyses: List[VideoAnalysis]) -> List[Dict[str, Any]]:
        """分析偏见模式"""
        biases = []
        
        for analysis in analyses:
            # 从错误纠正中提取
            for mistake in analysis.mistakes_and_errors:
                biases.append({
                    "type": "信息错误",
                    "description": mistake,
                    "source_video": analysis.video_id,
                    "category": "纠正",
                })
            
            # 从观点中提取可能的偏见
            for opinion in analysis.opinions_and_views:
                # 标记强观点（包含"一定"、"必须"、"绝对"等词）
                strong_words = ["一定", "必须", "绝对", "肯定", "所有", "全部", "从不", "永远"]
                is_strong = any(w in opinion for w in strong_words)
                
                biases.append({
                    "type": "观点偏见" if is_strong else "主观观点",
                    "description": opinion,
                    "source_video": analysis.video_id,
                    "is_strong_claim": is_strong,
                    "sentiment": analysis.sentiment,
                })
        
        console.print(f"  [green]分析 {len(biases)} 个偏见条目[/green]")
        return biases
    
    def _summarize_by_domain(self, analyses: List[VideoAnalysis]) -> Dict[str, Dict[str, Any]]:
        """按领域汇总知识"""
        domains = defaultdict(lambda: {
            "total_points": 0,
            "total_videos": 0,
            "knowledge_points": [],
            "key_topics": [],
            "facts": [],
            "tips": [],
            "video_ids": set(),
        })
        
        for analysis in analyses:
            for topic in analysis.key_topics:
                domains[topic]["total_videos"] += 1
                domains[topic]["video_ids"].add(analysis.video_id)
                
                for kp in analysis.knowledge_points:
                    domains[topic]["knowledge_points"].append({
                        "id": kp.id,
                        "title": kp.title,
                        "content": kp.content,
                        "category": kp.category,
                        "source_video": analysis.video_id,
                    })
                
                domains[topic]["facts"].extend(analysis.facts_and_data)
                domains[topic]["tips"].extend(analysis.practical_tips)
        
        # 转换 set 为 list
        result = {}
        for domain, data in domains.items():
            result[domain] = {
                "total_points": len(data["knowledge_points"]),
                "total_videos": data["total_videos"],
                "knowledge_points": data["knowledge_points"][:50],  # 限制数量
                "key_topics": data["key_topics"][:20],
                "facts": data["facts"][:20],
                "tips": data["tips"][:20],
                "video_ids": sorted(data["video_ids"]),
            }
        
        return result
    
    def _generate_enhancement_report(
        self,
        analyses: List[VideoAnalysis],
        graph: KnowledgeGraph,
        qa_pairs: List[Dict],
        facts: List[Dict],
        biases: List[Dict],
        domains: Dict[str, Dict],
        path: Path,
    ) -> None:
        """生成增强报告"""
        lines = [
            "# AI 模型增强报告",
            "",
            f"**生成时间**: {self._now()}",
            f"**分析视频数**: {len(analyses)}",
            f"**知识图谱节点**: {len(graph.nodes)}",
            "",
            "---",
            "",
            "## 1. 数据概览",
            "",
            f"- **QA 对**: {len(qa_pairs)}",
            f"- **事实数据**: {len(facts)}",
            f"- **偏见条目**: {len(biases)}",
            f"- **知识领域**: {len(domains)}",
            "",
            "---",
            "",
            "## 2. 按领域知识汇总",
            "",
        ]
        
        for domain, data in sorted(domains.items(), key=lambda x: -x[1]["total_points"]):
            lines.append(f"### {domain}")
            lines.append(f"- 视频数: {data['total_videos']}")
            lines.append(f"- 知识点: {data['total_points']}")
            if data["knowledge_points"][:3]:
                for kp in data["knowledge_points"][:3]:
                    lines.append(f"  - {kp['title']}: {kp['content'][:80]}")
            lines.append("")
        
        lines.extend([
            "---",
            "",
            "## 3. 偏见分析",
            "",
        ])
        
        bias_types = Counter(b["type"] for b in biases)
        for btype, count in bias_types.most_common():
            lines.append(f"- **{btype}**: {count} 条")
        lines.append("")
        
        if biases:
            lines.append("### 典型偏见示例")
            lines.append("")
            for b in biases[:10]:
                lines.append(f"- [{b['type']}] {b['description'][:100]}")
            lines.append("")
        
        lines.extend([
            "---",
            "",
            "## 4. 增强建议",
            "",
            "### 面向 AI 模型的改进方向",
            "",
            "1. **知识补充**: 根据各领域知识点，补充对应领域的训练数据",
            "2. **偏见减少**: 关注观点偏见条目，在模型中增强平衡性判断",
            "3. **事实校验**: 利用事实数据增强模型的事实核查能力",
            "4. **推理增强**: 从实用技巧中学习好的推理和决策模式",
            "",
            "---",
            "",
            f"*报告由 vk-pipeline 自动生成*",
        ])
        
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
    
    # ── 工具方法 ──────────────────────────────
    def _save_json(self, path: Path, data: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def _now(self) -> str:
        from datetime import datetime
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    def load_enhanced_data(self, path: str | Path) -> Dict[str, Any]:
        """加载已生成的增强数据"""
        path = Path(path)
        if not path.exists():
            console.print(f"[red]文件不存在: {path}[/red]")
            return {}
        
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
        
    def get_enhanced_summary(self) -> Dict[str, Any]:
        """获取增强数据摘要"""
        output_dir = self.config.output.enhanced_dir
        if not output_dir.exists():
            return {"error": "增强数据尚未生成，请先运行 enhance 步骤"}
        
        files = {}
        for fp in output_dir.glob("*.json"):
            with open(fp, "r", encoding="utf-8") as f:
                try:
                    data = json.load(f)
                    files[fp.name] = data.get("total", len(data))
                except json.JSONDecodeError:
                    files[fp.name] = "parse error"
        
        return files
