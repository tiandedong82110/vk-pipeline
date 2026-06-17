# ============================================
# vk-pipeline - 数据模型
# ============================================
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


# ── 原始视频元信息 ────────────────────────
@dataclass
class VideoMetadata:
    """抖音视频元信息（来自 API 或本地文件）"""
    aweme_id: str
    title: str = ""
    description: str = ""
    author: str = ""
    author_id: str = ""
    cover_url: str = ""
    play_url: str = ""
    duration_ms: int = 0
    create_time: int = 0
    digg_count: int = 0
    comment_count: int = 0
    share_count: int = 0
    view_count: int = 0
    tags: List[str] = field(default_factory=list)
    source: str = ""  # "douyin_api" | "local_cache" | "download"
    local_path: str = ""  # 本地视频文件路径
    
    @property
    def create_datetime(self) -> Optional[datetime]:
        if self.create_time:
            return datetime.fromtimestamp(self.create_time)
        return None
    
    @property
    def duration_seconds(self) -> float:
        return self.duration_ms / 1000.0
    
    @property
    def duration_human(self) -> str:
        s = self.duration_seconds
        m, sec = divmod(int(s), 60)
        h, mi = divmod(m, 60)
        if h > 0:
            return f"{h}:{mi:02d}:{sec:02d}"
        return f"{mi}:{sec:02d}"
    
    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["create_datetime"] = self.create_datetime.isoformat() if self.create_datetime else None
        d["duration_human"] = self.duration_human
        return d
    
    def save_json(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)
    
    @classmethod
    def load_json(cls, path: str | Path) -> "VideoMetadata":
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        return cls(**d)


# ── 转录结果 ──────────────────────────────
@dataclass
class TranscriptSegment:
    """单段转录文本（带时间戳）"""
    start: float       # 秒
    end: float         # 秒
    text: str
    confidence: float = 0.0
    speaker: str = ""   # 说话人标识
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "start": round(self.start, 2),
            "end": round(self.end, 2),
            "text": self.text,
            "confidence": round(self.confidence, 4),
            "speaker": self.speaker,
        }


@dataclass
class TranscriptResult:
    """完整转录结果"""
    video_id: str
    segments: List[TranscriptSegment] = field(default_factory=list)
    full_text: str = ""
    language: str = ""
    model_used: str = ""
    
    @property
    def word_count(self) -> int:
        return len(self.full_text.replace(" ", "").replace("\n", ""))
    
    def save_json(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        data = {
            "video_id": self.video_id,
            "language": self.language,
            "model_used": self.model_used,
            "word_count": self.word_count,
            "segments": [s.to_dict() for s in self.segments],
            "full_text": self.full_text,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    @classmethod
    def load_json(cls, path: str | Path) -> "TranscriptResult":
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        segments = [TranscriptSegment(**s) for s in d.get("segments", [])]
        return cls(
            video_id=d["video_id"],
            segments=segments,
            full_text=d.get("full_text", ""),
            language=d.get("language", ""),
            model_used=d.get("model_used", ""),
        )


# ── 分析结果 ──────────────────────────────
@dataclass
class KnowledgePoint:
    """知识点"""
    id: str
    category: str        # 分类标签
    title: str
    content: str
    source_video: str    # 来源视频ID
    confidence: float = 0.0
    related_points: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class VideoAnalysis:
    """单个视频的分析结果"""
    video_id: str
    summary: str = ""                    # 内容摘要
    key_topics: List[str] = field(default_factory=list)  # 关键话题
    knowledge_points: List[KnowledgePoint] = field(default_factory=list)
    sentiment: str = ""                  # 情感倾向
    target_audience: str = ""            # 目标受众
    call_to_action: str = ""            # 行动号召
    facts_and_data: List[str] = field(default_factory=list)  # 事实数据
    opinions_and_views: List[str] = field(default_factory=list)  # 观点看法
    mistakes_and_errors: List[str] = field(default_factory=list)  # 错误纠正
    practical_tips: List[str] = field(default_factory=list)    # 实用技巧
    ai_enhancement_suggestions: List[str] = field(default_factory=list)  # AI 增强建议
    
    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["knowledge_points"] = [kp.to_dict() for kp in self.knowledge_points]
        return d
    
    def save_json(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)


# ── 知识图谱 ──────────────────────────────
@dataclass
class KnowledgeGraph:
    """跨视频知识图谱"""
    nodes: List[Dict[str, Any]] = field(default_factory=list)  # 节点
    edges: List[Dict[str, Any]] = field(default_factory=list)  # 边
    
    def add_node(self, node_id: str, label: str, category: str, **kwargs) -> None:
        self.nodes.append({
            "id": node_id,
            "label": label,
            "category": category,
            **kwargs,
        })
    
    def add_edge(self, source: str, target: str, relation: str, weight: float = 1.0) -> None:
        self.edges.append({
            "source": source,
            "target": target,
            "relation": relation,
            "weight": weight,
        })
    
    def save_json(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"nodes": self.nodes, "edges": self.edges}, f, ensure_ascii=False, indent=2)
    
    @classmethod
    def load_json(cls, path: str | Path) -> "KnowledgeGraph":
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        kg = cls()
        kg.nodes = d.get("nodes", [])
        kg.edges = d.get("edges", [])
        return kg
