# ============================================
# vk-pipeline - 知识图谱构建模块
# 将多个视频的分析结果整合为跨视频知识图谱
# ============================================
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from rich.console import Console

from src.config import get_config
from src.models import KnowledgeGraph, KnowledgePoint, VideoAnalysis

console = Console()


class KnowledgeGraphBuilder:
    """
    知识图谱构建器
    
    功能:
    1. 节点合并 - 将相似知识点合并
    2. 边关系 - 自动推断知识点之间的关系
    3. 分类聚合 - 按类别聚合知识点
    4. 交叉引用 - 发现跨视频的知识关联
    
    借鉴项目:
    - NetworkX (图算法)
    - DBpedia/Freebase (知识图谱模式)
    """
    
    def __init__(self):
        self.config = get_config()
        self.graph = KnowledgeGraph()
    
    def build_from_analyses(self, analyses: List[VideoAnalysis]) -> KnowledgeGraph:
        """从多个视频分析结果构建知识图谱"""
        console.print("[blue]构建知识图谱...[/blue]")
        
        # 1. 添加节点
        all_knowledge_points = []
        for analysis in analyses:
            if analysis.knowledge_points:
                all_knowledge_points.extend(analysis.knowledge_points)
        
        # 2. 节点去重和合并
        nodes = self._deduplicate_nodes(all_knowledge_points)
        for node in nodes:
            self.graph.add_node(
                node["id"],
                label=node["label"],
                category=node["category"],
                source=node.get("source", []),
                confidence=node.get("avg_confidence", 0),
            )
        
        # 3. 构建边关系
        edges = self._infer_edges(nodes)
        for edge in edges:
            self.graph.add_edge(
                edge["source"],
                edge["target"],
                relation=edge["relation"],
                weight=edge.get("weight", 1),
            )
        
        # 4. 添加视频节点
        for analysis in analyses:
            self.graph.add_node(
                f"video_{analysis.video_id}",
                label=analysis.video_id[:12],
                category="视频",
                summary=analysis.summary[:100] if analysis.summary else "",
            )
        
        console.print(f"  [green]知识图谱: {len(nodes)} 节点, {len(edges)} 边[/green]")
        return self.graph
    
    def _deduplicate_nodes(self, knowledge_points: List[KnowledgePoint]) -> List[Dict[str, Any]]:
        """知识点去重和合并"""
        # 按标题相似度分组
        groups = defaultdict(list)
        
        for kp in knowledge_points:
            # 使用标题前缀作为分组键
            prefix = self._normalize_title(kp.title)
            groups[prefix].append(kp)
        
        nodes = []
        for prefix, kps in groups.items():
            if len(kps) == 1:
                nodes.append({
                    "id": kps[0].id,
                    "label": kps[0].title,
                    "category": kps[0].category,
                    "content": kps[0].content,
                    "source": [kps[0].source_video],
                    "avg_confidence": kps[0].confidence,
                })
            else:
                # 合并相似知识点
                merged = self._merge_points(kps)
                nodes.append(merged)
        
        return nodes
    
    def _merge_points(self, points: List[KnowledgePoint]) -> Dict[str, Any]:
        """合并多个相似知识点"""
        categories = Counter(p.category for p in points)
        sources = []
        content_parts = []
        
        for p in points:
            sources.append(p.source_video)
            content_parts.append(f"[{p.source_video[:8]}] {p.content}")
        
        return {
            "id": f"merged_{points[0].id}",
            "label": points[0].title,
            "category": categories.most_common(1)[0][0],
            "content": "\n".join(content_parts),
            "source": sources,
            "avg_confidence": sum(p.confidence for p in points) / len(points),
        }
    
    def _infer_edges(self, nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """推断节点之间的边关系"""
        edges = []
        # 按分类分组
        by_category = defaultdict(list)
        for node in nodes:
            by_category[node["category"]].append(node)
        
        # 同类节点之间建立关联
        for category, category_nodes in by_category.items():
            if len(category_nodes) < 2:
                continue
            
            # 只连接相近的节点（按 ID 排序后相邻）
            sorted_nodes = sorted(category_nodes, key=lambda n: n["id"])
            for i in range(len(sorted_nodes) - 1):
                n1 = sorted_nodes[i]
                n2 = sorted_nodes[i + 1]
                
                # 检查是否已有直接关系
                already_connected = any(
                    e["source"] == n1["id"] and e["target"] == n2["id"]
                    for e in edges
                )
                
                if not already_connected:
                    edges.append({
                        "source": n1["id"],
                        "target": n2["id"],
                        "relation": f"同属{category}",
                        "weight": 0.7,
                    })
        
        return edges
    
    def _normalize_title(self, title: str) -> str:
        """规范化标题用于分组"""
        # 去除常见前缀和后缀
        title = re.sub(r"^(关于|浅谈|说说|聊聊|解读|分析|讨论)", "", title)
        title = re.sub(r"(的(?:深度)?(?:分析|探讨|解读|研究|笔记))$", "", title)
        title = title.strip()
        return title
    
    def export_markdown(self, path: str | Path) -> None:
        """导出知识图谱为 Markdown 格式"""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        
        # 按分类组织
        by_category = defaultdict(list)
        for node in self.graph.nodes:
            by_category[node.get("category", "其他")].append(node)
        
        lines = ["# 知识图谱报告", ""]
        lines.append(f"**节点总数**: {len(self.graph.nodes)}")
        lines.append(f"**关系总数**: {len(self.graph.edges)}")
        lines.append("")
        
        for category, nodes in sorted(by_category.items()):
            lines.append(f"## {category} ({len(nodes)} 个知识点)")
            lines.append("")
            for node in nodes:
                label = node.get("label", "")
                content = node.get("content", "")
                sources = node.get("source", [])
                confidence = node.get("confidence", 0)
                
                lines.append(f"### {label}")
                if content:
                    lines.append(f"{content}")
                if sources:
                    lines.append(f"- 来源视频: {', '.join(str(s)[:12] for s in sources)}")
                if confidence:
                    lines.append(f"- 置信度: {confidence:.1%}")
                lines.append("")
        
        # 关系列表
        if self.graph.edges:
            lines.append("## 关系列表")
            lines.append("")
            lines.append("| 来源 | 目标 | 关系 |")
            lines.append("|------|------|------|")
            for edge in self.graph.edges:
                src = edge.get("source", "")[:12]
                tgt = edge.get("target", "")[:12]
                rel = edge.get("relation", "")
                lines.append(f"| {src} | {tgt} | {rel} |")
            lines.append("")
        
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        
        console.print(f"  [green]知识图谱已导出: {path}[/green]")
    
    def get_summary(self) -> Dict[str, Any]:
        """获取知识图谱摘要"""
        categories = Counter(n.get("category", "其他") for n in self.graph.nodes)
        relations = Counter(e.get("relation", "未知") for e in self.graph.edges)
        
        return {
            "total_nodes": len(self.graph.nodes),
            "total_edges": len(self.graph.edges),
            "categories": dict(categories),
            "relations": dict(relations),
        }
