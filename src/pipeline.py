# ============================================
# vk-pipeline - 完整 Pipeline 编排器
# 串联: 提取 → 转录 → 分析 → 知识图谱 → AI 增强
# ============================================
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict, List, Optional

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
from rich.panel import Panel

from src.config import get_config
from src.models import (
    VideoMetadata,
    TranscriptResult,
    VideoAnalysis,
    KnowledgeGraph,
)
from src.extract.extractor import DouyinExtractor
from src.transcribe.transcriber import Transcriber
from src.analyze.analyzer import VideoAnalyzer
from src.knowledge.graph_builder import KnowledgeGraphBuilder
from src.enhance.enhancer import ModelEnhancer

console = Console()


class Pipeline:
    """
    端到端 Pipeline 编排器
    
    阶段:
    1. EXTRACT - 提取视频元信息
    2. TRANSCRIBE - 语音转录
    3. ANALYZE - AI 分析 & 知识抽取
    4. KNOWLEDGE_GRAPH - 构建知识图谱
    5. ENHANCE - AI 模型增强数据生成
    
    每个阶段可独立运行，支持断点续传。
    
    借鉴项目:
    - Airflow (DAG 编排)
    - Prefect (工作流管理)
    - Apache Spark (数据处理流水线)
    """
    
    def __init__(self):
        self.config = get_config()
        self.extractor = DouyinExtractor()
        self.transcriber = Transcriber()
        self.analyzer = VideoAnalyzer()
        self.graph_builder = KnowledgeGraphBuilder()
        self.enhancer = ModelEnhancer()
    
    def run_full_pipeline(
        self,
        video_directories: List[str | Path] | None = None,
        search_keywords: List[str] | None = None,
        author_name: str = "",
        skip_extract: bool = False,
        skip_transcribe: bool = False,
        skip_analyze: bool = False,
        skip_graph: bool = False,
        skip_enhance: bool = False,
    ) -> dict:
        """
        运行完整 Pipeline
        
        Args:
            video_directories: 本地视频目录列表
            search_keywords: 搜索关键词列表
            author_name: 博主名称（搜索时过滤）
            skip_*: 跳过对应阶段
        
        Returns:
            执行结果统计
        """
        self.config.output.ensure()
        
        console.print(Panel.fit(
            "[bold cyan]🚀 vk-pipeline 启动[/bold cyan]",
            border_style="cyan",
        ))
        console.print("")
        
        start_time = time.time()
        stats = {
            "videos_processed": 0,
            "transcripts_generated": 0,
            "analyses_completed": 0,
            "knowledge_points_extracted": 0,
            "qa_pairs_generated": 0,
            "facts_extracted": 0,
            "errors": [],
            "duration_seconds": 0,
        }
        
        # ── 阶段 1: 提取 ─────────────────────────
        videos: List[VideoMetadata] = []
        if not skip_extract:
            videos = self._stage_extract(video_directories, search_keywords, author_name, stats)
        else:
            # 从已保存的元数据加载
            videos = self._load_existing_metadata()
        
        if not videos:
            console.print("[yellow]⚠ 没有可处理的视频[/yellow]")
            stats["duration_seconds"] = time.time() - start_time
            return stats
        
        console.print(f"\n[green]✅ 阶段 1 完成: {len(videos)} 个视频[/green]")
        
        # ── 阶段 2: 转录 ─────────────────────────
        transcripts: List[TranscriptResult] = []
        if not skip_transcribe:
            transcripts = self._stage_transcribe(videos, stats)
        else:
            # 从已保存的转录加载
            transcripts = self._load_existing_transcripts(videos)
        
        if not transcripts:
            console.print("[yellow]⚠ 没有可用的转录结果[/yellow]")
            stats["duration_seconds"] = time.time() - start_time
            return stats
        
        console.print(f"\n[green]✅ 阶段 2 完成: {len(transcripts)} 个转录[/green]")
        
        # ── 阶段 3: 分析 ─────────────────────────
        analyses: List[VideoAnalysis] = []
        if not skip_analyze:
            analyses = self._stage_analyze(transcripts, stats)
        else:
            # 从已保存的分析加载
            analyses = self._load_existing_analyses(videos)
        
        if not analyses:
            console.print("[yellow]⚠ 没有可用的分析结果[/yellow]")
            stats["duration_seconds"] = time.time() - start_time
            return stats
        
        console.print(f"\n[green]✅ 阶段 3 完成: {len(analyses)} 个分析[/green]")
        
        # ── 阶段 4: 知识图谱 ─────────────────────
        graph: KnowledgeGraph | None = None
        if not skip_graph:
            graph = self._stage_graph(analyses, stats)
        else:
            graph = self._load_existing_graph()
        
        console.print(f"\n[green]✅ 阶段 4 完成: {len(graph.nodes) if graph else 0} 节点[/green]")
        
        # ── 阶段 5: AI 增强 ──────────────────────
        if not skip_enhance and graph:
            enhancement_stats = self._stage_enhance(analyses, graph, stats)
        else:
            enhancement_stats = {}
        
        # ── 统计 ─────────────────────────────────
        stats["duration_seconds"] = round(time.time() - start_time, 2)
        
        # 汇总输出
        self._summary(stats, enhancement_stats)
        
        return stats
    
    def _stage_extract(
        self,
        video_directories: List[str | Path] | None,
        search_keywords: List[str] | None,
        author_name: str,
        stats: dict,
    ) -> List[VideoMetadata]:
        """阶段 1: 提取视频元信息"""
        console.print(Panel("[bold]阶段 1: 提取视频元信息[/bold]"))
        
        videos = []
        
        # 1a. 扫描本地视频
        if video_directories:
            for d in video_directories:
                local_videos = self.extractor.scan_local_videos(d)
                videos.extend(local_videos)
        
        # 1b. 搜索新视频
        if search_keywords:
            for kw in search_keywords:
                try:
                    items = self.extractor.search_videos(kw, author_name)
                    # 从搜索结果中提取视频元信息
                    for item in items:
                        aweme = item.get("aweme_info", {})
                        if aweme:
                            # 创建元信息
                            video_id = aweme.get("aweme_id", "")
                            if video_id:
                                # 检查是否已存在
                                if any(v.aweme_id == video_id for v in videos):
                                    continue
                                
                                desc = aweme.get("desc", "")
                                author = aweme.get("author", {}).get("nickname", "")
                                video_info = aweme.get("video", {})
                                duration = video_info.get("duration", 0)
                                create_time = aweme.get("create_time", 0)
                                stat = aweme.get("stat", {})
                                
                                meta = VideoMetadata(
                                    aweme_id=video_id,
                                    title=desc,
                                    description=desc,
                                    author=author,
                                    duration_ms=duration,
                                    create_time=create_time,
                                    digg_count=aweme.get("digg_count", 0),
                                    comment_count=aweme.get("comment_count", 0),
                                    share_count=aweme.get("share_count", 0),
                                    view_count=stat.get("play_count", 0) if stat else 0,
                                    source="douyin_api",
                                )
                                videos.append(meta)
                    
                    time.sleep(self.config.douyin.rate_limit_delay)
                except Exception as e:
                    console.print(f"  [red]搜索失败: {e}[/red]")
                    stats["errors"].append(f"Search failed: {e}")
        
        # 去重
        videos = self.extractor.deduplicate(videos)
        
        if videos:
            # 保存元信息
            meta_path = self.config.output.raw_dir / "all_video_metadata.json"
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump([v.to_dict() for v in videos], f, ensure_ascii=False, indent=2)
            console.print(f"  [green]已保存 {len(videos)} 个视频元信息 → {meta_path}[/green]")
        
        return videos
    
    def _stage_transcribe(
        self,
        videos: List[VideoMetadata],
        stats: dict,
    ) -> List[TranscriptResult]:
        """阶段 2: 语音转录"""
        console.print(Panel("[bold]阶段 2: 语音转录[/bold]"))
        
        transcripts = []
        local_videos = [v for v in videos if v.local_path and Path(v.local_path).exists()]
        
        if not local_videos:
            console.print("[yellow]⚠ 没有本地视频文件可转录[/yellow]")
            return transcripts
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        ) as progress:
            task = progress.add_task("转录中...", total=len(local_videos))
            
            for video in local_videos:
                try:
                    transcript = self.transcriber.transcribe(video.local_path)
                    transcript.save_json(self.config.output.transcript_dir / f"{video.aweme_id}.json")
                    transcripts.append(transcript)
                    stats["transcripts_generated"] += 1
                    
                    progress.update(task, advance=1, description=f"转录: {video.aweme_id[:12]}")
                except Exception as e:
                    console.print(f"  [red]转录失败 {video.aweme_id}: {e}[/red]")
                    stats["errors"].append(f"Transcription failed: {e}")
                
                progress.update(task, advance=0)
        
        return transcripts
    
    def _stage_analyze(
        self,
        transcripts: List[TranscriptResult],
        stats: dict,
    ) -> List[VideoAnalysis]:
        """阶段 3: AI 分析"""
        console.print(Panel("[bold]阶段 3: AI 分析 & 知识抽取[/bold]"))
        
        # 加载元信息映射
        metadata_map = {}
        meta_path = self.config.output.raw_dir / "all_video_metadata.json"
        if meta_path.exists():
            with open(meta_path, "r", encoding="utf-8") as f:
                metas = json.load(f)
                metadata_map = {m["aweme_id"]: m for m in metas}
        
        # 转换元信息为 VideoMetadata 对象
        from src.models import VideoMetadata as VM
        meta_objects = {}
        # Filter extra keys that VideoMetadata doesn't expect
        valid_keys = set(VM.__dataclass_fields__.keys()) if hasattr(VM, "__dataclass_fields__") else None
        for vid, m in metadata_map.items():
            if valid_keys:
                m = {k: v for k, v in m.items() if k in valid_keys}
            meta_objects[vid] = VM(**m)
        
        analyses = self.analyzer.batch_analyze(transcripts, meta_objects)
        
        for analysis in analyses:
            analysis.save_json(self.config.output.analysis_dir / f"{analysis.video_id}.json")
            stats["analyses_completed"] += 1
            stats["knowledge_points_extracted"] += len(analysis.knowledge_points)
        
        return analyses
    
    def _stage_graph(
        self,
        analyses: List[VideoAnalysis],
        stats: dict,
    ) -> KnowledgeGraph:
        """阶段 4: 构建知识图谱"""
        console.print(Panel("[bold]阶段 4: 构建知识图谱[/bold]"))
        
        graph = self.graph_builder.build_from_analyses(analyses)
        graph.save_json(self.config.output.knowledge_graph_dir / "knowledge_graph.json")
        self.graph_builder.export_markdown(self.config.output.knowledge_graph_dir / "knowledge_graph.md")
        
        return graph
    
    def _stage_enhance(
        self,
        analyses: List[VideoAnalysis],
        graph: KnowledgeGraph,
        stats: dict,
    ) -> dict:
        """阶段 5: AI 模型增强"""
        console.print(Panel("[bold]阶段 5: AI 模型增强[/bold]"))
        
        result = self.enhancer.enhance(analyses, graph)
        
        stats["qa_pairs_generated"] = result.get("qa_pairs", 0)
        stats["facts_extracted"] = result.get("facts", 0)
        
        return result
    
    def _load_existing_metadata(self):
        """加载已有的视频元信息，忽略多余字段"""
        meta_path = self.config.output.raw_dir / "all_video_metadata.json"
        if not meta_path.exists():
            return []
        
        with open(meta_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        # Filter out extra keys that VideoMetadata doesn't expect
        from src.models import VideoMetadata as VM
        valid_keys = set(VM.__dataclass_fields__.keys()) if hasattr(VM, "__dataclass_fields__") else None
        metas = []
        for m in data:
            if valid_keys:
                m = {k: v for k, v in m.items() if k in valid_keys}
            metas.append(VM(**m))
        return metas
    
    def _load_existing_transcripts(self, videos: List[VideoMetadata]) -> List[TranscriptResult]:
        """加载已有的转录结果"""
        transcripts = []
        for video in videos:
            t_path = self.config.output.transcript_dir / f"{video.aweme_id}.json"
            if t_path.exists():
                transcripts.append(TranscriptResult.load_json(t_path))
        return transcripts
    
    def _load_existing_analyses(self, videos: List[VideoMetadata]) -> List[VideoAnalysis]:
        """加载已有的分析结果"""
        from src.models import VideoAnalysis as VA
        analyses = []
        for video in videos:
            a_path = self.config.output.analysis_dir / f"{video.aweme_id}.json"
            if a_path.exists():
                with open(a_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    analyses.append(VA(**data))
        return analyses
    
    def _load_existing_graph(self) -> KnowledgeGraph:
        """加载已有的知识图谱"""
        g_path = self.config.output.knowledge_graph_dir / "knowledge_graph.json"
        if g_path.exists():
            return KnowledgeGraph.load_json(g_path)
        return KnowledgeGraph()
    


    def _load_existing_analyses_from_disk(self):
        """从磁盘加载已有分析结果，不依赖视频列表"""
        from src.models import VideoAnalysis as VA
        analyses = []
        analysis_dir = self.config.output.analysis_dir
        if not analysis_dir.exists():
            return analyses
        for p in sorted(analysis_dir.glob("*.json")):
            try:
                with open(p, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                    analyses.append(VA(**data))
            except Exception:
                continue
        return analyses

    def _summary(self, stats: dict, enhancement: dict) -> None:
        """打印执行摘要"""
        console.print("")
        console.print(Panel.fit(
            "[bold green]✅ Pipeline 执行完成[/bold green]",
            border_style="green",
        ))
        console.print("")
        console.print(f"  ⏱  耗时: {stats['duration_seconds']:.1f} 秒")
        console.print(f"  📹  处理视频: {stats['videos_processed']}")
        console.print(f"  🎙  转录完成: {stats['transcripts_generated']}")
        console.print(f"  🔍  分析完成: {stats['analyses_completed']}")
        console.print(f"  📝  知识点: {stats['knowledge_points_extracted']}")
        console.print(f"  💬  QA 对: {enhancement.get('qa_pairs', 0)}")
        console.print(f"  📊  事实数据: {enhancement.get('facts', 0)}")
        console.print(f"  ⚠  错误: {len(stats['errors'])}")
        
        if stats["errors"]:
            console.print("")
            console.print("[red]错误详情:[/red]")
            for e in stats["errors"][:5]:
                console.print(f"  - {e}")
        
        console.print("")
        console.print(f"  📂 输出目录: {self.config.output.base_dir}")

