# ============================================
# vk-pipeline - AI 分析 & 知识抽取模块
# 使用 GPT-4o 进行文案分析、知识提取、AI 增强建议
# ============================================
from __future__ import annotations
import json
import re
from time import sleep
from pathlib import Path
from typing import Dict, List, Optional

from openai import OpenAI, BadRequestError, RateLimitError, APIConnectionError, APITimeoutError
from rich.console import Console
from rich.markdown import Markdown

from src.utils.json_fix import safe_json_parse

from src.config import get_config
from src.models import (
    TranscriptResult,
    VideoAnalysis,
    KnowledgePoint,
    VideoMetadata,
)

console = Console()


class AnalysisError(Exception):
    pass


class VideoAnalyzer:
    """
    视频内容 AI 分析器
    
    分析维度:
    1. 内容摘要 - 用 AI 生成高质量摘要
    2. 知识抽取 - 提取结构化知识点
    3. 事实数据 - 提取可验证的数据和事实
    4. 观点看法 - 提取博主观点和立场
    5. 实用技巧 - 提取可操作的建议
    6. 错误纠正 - 发现并标注错误信息
    7. AI 增强建议 - 为 AI 模型升级提供灵感
    
    借鉴项目:
    - Instructor (结构化 AI 输出)
    - JSON Schema 驱动生成
    """
    
    # 知识分类标签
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
    
    def __init__(self):
        self.config = get_config()
        self.client = OpenAI(
            api_key=self.config.openai.api_key,
            base_url=self.config.openai.base_url,
        )
    
    def analyze(
        self,
        transcript: TranscriptResult,
        metadata: Optional[VideoMetadata] = None,
    ) -> VideoAnalysis:
        """
        完整分析流程
        
        1. 内容摘要
        2. 知识抽取
        3. 事实/观点分离
        4. AI 增强建议
        """
        video_id = transcript.video_id
        full_text = transcript.full_text
        
        console.print(f"[blue]分析视频: {video_id}[/blue]")
        console.print(f"  转录字数: {transcript.word_count}")
        
        # 分块分析（超长文本需要分批）
        chunks = self._split_text(full_text, max_chars=10000)
        
        # 步骤 1: 内容摘要
        summary = self._generate_summary(chunks, metadata)
        
        # 步骤 2: 知识抽取
        knowledge_points = self._extract_knowledge(chunks, video_id, metadata)
        
        # 步骤 3: 关键话题
        key_topics = self._extract_topics(chunks, metadata)
        
        # 步骤 4: 事实与观点
        facts, opinions = self._separate_facts_opinions(chunks, metadata)
        
        # 步骤 5: 实用技巧
        tips = self._extract_tips(chunks, metadata)
        
        # 步骤 6: 错误纠正
        mistakes = self._find_mistakes(chunks, metadata)
        
        # 步骤 7: AI 增强建议
        ai_suggestions = self._generate_ai_suggestions(chunks, knowledge_points, metadata)
        
        # 步骤 8: 情感分析
        sentiment = self._analyze_sentiment(chunks, metadata)
        
        # 步骤 9: 目标受众
        target = self._identify_audience(chunks, metadata)
        
        analysis = VideoAnalysis(
            video_id=video_id,
            summary=summary,
            key_topics=key_topics,
            knowledge_points=knowledge_points,
            sentiment=sentiment,
            target_audience=target,
            facts_and_data=facts,
            opinions_and_views=opinions,
            mistakes_and_errors=mistakes,
            practical_tips=tips,
            ai_enhancement_suggestions=ai_suggestions,
        )
        
        return analysis
    
    def _generate_summary(self, chunks: List[str], metadata: Optional[VideoMetadata]) -> str:
        """生成内容摘要"""
        text = "\n".join(chunks)
        
        prompt = f"""你是一个专业的视频内容分析师。请根据以下转录文本生成简洁的内容摘要。

{self._get_metadata_context(metadata)}

转录文本:
{text[:15000]}

请用以下格式输出摘要:

## 一句话总结
[用一句话概括视频核心内容]

## 详细内容摘要
[3-5 个要点，概括视频的主要内容]

## 核心价值
[视频对观众的核心价值是什么？]

注意: 只输出摘要内容，不要添加分析意见。

请只输出标准 JSON，所有属性名必须用英文双引号包裹，不要用 markdown 代码块。"""
        
        response = self._call_chat(prompt, max_tokens=1500)
        return response.strip()
    
    def _extract_knowledge(
        self,
        chunks: List[str],
        video_id: str,
        metadata: Optional[VideoMetadata],
    ) -> List[KnowledgePoint]:
        """提取知识点"""
        text = "\n".join(chunks)
        
        categories_str = "\n".join(f"- {k}: {v}" for k, v in self.KNOWLEDGE_CATEGORIES.items())
        
        prompt = f"""你是一个知识抽取专家。请从视频转录文本中提取所有有价值的知识点。

{self._get_metadata_context(metadata)}

转录文本:
{text[:15000]}

知识点分类:
{categories_str}

请从文本中提取知识点，输出为 JSON 数组。每个知识点包含:
- id: 唯一标识 (格式: kp_{video_id[:8]}_001)
- category: 分类标签 (从上方列表中选择)
- title: 知识点标题
- content: 详细内容描述 (2-3 句话)
- confidence: 置信度 (0.0-1.0)
- tags: 相关标签列表

JSON 格式示例:
[
  {{
    "id": "kp_12345678_001",
    "category": "教育",
    "title": "学科排名对就业的影响有限",
    "content": "视频指出学科排名高的大学并不意味着就业更好，实际就业更取决于学校整体声誉和专业实力。",
    "confidence": 0.9,
    "tags": ["学科排名", "就业", "升学"]
  }}
]

请提取所有可识别的知识点。如果文本中没有知识点，输出空数组 []。

请只输出标准 JSON，所有属性名必须用英文双引号包裹，不要用 markdown 代码块。"""
        
        response = self._call_chat_json(prompt, max_tokens=2000)
        
        points = []
        for item in response:
            points.append(KnowledgePoint(
                id=item.get("id", f"kp_{video_id[:8]}_{len(points)+1:03d}"),
                category=item.get("category", "其他"),
                title=item.get("title", ""),
                content=item.get("content", ""),
                source_video=video_id,
                confidence=item.get("confidence", 0.5),
                tags=item.get("tags", []),
            ))
        
        console.print(f"  [green]提取 {len(points)} 个知识点[/green]")
        return points
    
    def _extract_topics(self, chunks: List[str], metadata: Optional[VideoMetadata]) -> List[str]:
        """提取关键话题"""
        text = "\n".join(chunks)
        
        prompt = f"""从以下视频转录文本中提取关键话题标签（5-10 个）。

{self._get_metadata_context(metadata)}

{self._get_tags_context(metadata)}

转录文本:
{text[:10000]}

请输出为 JSON 字符串数组，每个话题标签 2-5 个字。
例如: ["高考志愿填报", "大学就业", "河北高考"]

请只输出标准 JSON，所有属性名必须用英文双引号包裹，不要用 markdown 代码块。"""
        
        response = self._call_chat_json(prompt, max_tokens=500)
        return [str(t) for t in response] if isinstance(response, list) else []
    
    def _separate_facts_opinions(
        self,
        chunks: List[str],
        metadata: Optional[VideoMetadata],
    ) -> tuple[List[str], List[str]]:
        """分离事实数据和观点看法"""
        text = "\n".join(chunks)
        
        prompt = f"""从视频转录文本中分离事实数据和观点看法。

{self._get_metadata_context(metadata)}

转录文本:
{text[:10000]}

请按以下 JSON 格式输出:
{{
    "facts": [
        "可验证的事实或数据（如：就业率 95%）"
    ],
    "opinions": [
        "博主的主观观点（如：我认为这个学校不值得选）"
    ]
}}

请只输出标准 JSON，所有属性名必须用英文双引号包裹，不要用 markdown 代码块。"""
        
        response = self._call_chat_json(prompt, max_tokens=1500)
        facts = response.get("facts", []) if isinstance(response, dict) else []
        opinions = response.get("opinions", []) if isinstance(response, dict) else []
        return facts, opinions
    
    def _extract_tips(self, chunks: List[str], metadata: Optional[VideoMetadata]) -> List[str]:
        """提取实用技巧"""
        text = "\n".join(chunks)
        
        prompt = f"""从视频转录中提取实用技巧和建议。

{self._get_metadata_context(metadata)}

转录文本:
{text[:10000]}

请提取所有实用建议、操作技巧、经验教训。每个要点 1-2 句话。

输出为 JSON 字符串数组:
[
    "建议1",
    "建议2",
    ...
]

请只输出标准 JSON，所有属性名必须用英文双引号包裹，不要用 markdown 代码块。"""
        
        response = self._call_chat_json(prompt, max_tokens=1500)
        return [str(t) for t in response] if isinstance(response, list) else []
    
    def _find_mistakes(self, chunks: List[str], metadata: Optional[VideoMetadata]) -> List[str]:
        """发现可能的错误和纠正"""
        text = "\n".join(chunks)
        
        prompt = f"""检查视频转录文本中可能的错误信息、过时的数据或不准确的观点。

{self._get_metadata_context(metadata)}

转录文本:
{text[:10000]}

请找出:
1. 数据错误（过时的统计、错误的数字）
2. 观点偏颇（片面的判断、以偏概全）
3. 事实错误（说错的信息）

输出为 JSON 字符串数组，每个条目格式:
"错误描述 - 正确信息"
例如:
[
    "河北工业大学在天津而非河北 - 位于天津市"
]
如果没有发现明显错误，输出空数组 []。

请只输出标准 JSON，所有属性名必须用英文双引号包裹，不要用 markdown 代码块。"""
        
        response = self._call_chat_json(prompt, max_tokens=1500)
        return [str(t) for t in response] if isinstance(response, list) else []
    
    def _generate_ai_suggestions(
        self,
        chunks: List[str],
        knowledge_points: List[KnowledgePoint],
        metadata: Optional[VideoMetadata],
    ) -> List[str]:
        """生成 AI 模型增强建议"""
        text = "\n".join(chunks)
        kp_summary = "\n".join(f"- [{kp.category}] {kp.title}: {kp.content}" for kp in knowledge_points[:20])
        
        prompt = f"""你是一个 AI 模型增强顾问。请基于以下视频内容，为 AI 模型（如 Claude、GPT、Codex 等）的知识增强提供建议。

{self._get_metadata_context(metadata)}

视频知识点摘要:
{kp_summary}

转录文本片段:
{text[:10000]}

请从以下角度提供增强建议:
1. **知识盲区**: AI 模型在哪些领域需要补充知识？
2. **数据更新**: 哪些数据需要更新到最新？
3. **推理能力**: 视频展示了什么好的推理模式可以教给 AI？
4. **偏见纠正**: 视频中暴露了什么偏见需要纠正？
5. **实用知识**: 哪些实用知识值得纳入 AI 的知识库？

输出为 JSON 字符串数组，每条建议包含:
- domain: 领域
- suggestion: 具体建议
- priority: 优先级 (high/medium/low)

格式:
[
    {{
        "domain": "升学规划",
        "suggestion": "补充各省高考志愿填报的历年数据对比，包括位次法和分数法的实际差异分析",
        "priority": "high"
    }}
]

请只输出标准 JSON，所有属性名必须用英文双引号包裹，不要用 markdown 代码块。"""
        
        response = self._call_chat_json(prompt, max_tokens=2000)
        suggestions = []
        if isinstance(response, list):
            for item in response:
                if isinstance(item, dict):
                    suggestions.append(f"[{item.get('priority', 'medium').upper()}] [{item.get('domain', '')}] {item.get('suggestion', '')}")
                else:
                    suggestions.append(str(item))
        return suggestions
    
    def _analyze_sentiment(self, chunks: List[str], metadata: Optional[VideoMetadata]) -> str:
        """分析情感倾向"""
        text = "\n".join(chunks)
        
        prompt = f"""分析以下视频的情感倾向。

{self._get_metadata_context(metadata)}

{self._get_tags_context(metadata)}

转录文本:
{text[:10000]}

请输出单一标签:
- 正面 (正面评价、鼓励、推荐)
- 负面 (批评、警告、不推荐)
- 中性 (客观分析、信息传递)
- 混合 (既有正面也有负面)

请只输出标准 JSON，所有属性名必须用英文双引号包裹，不要用 markdown 代码块。"""
        
        response = self._call_chat(prompt, max_tokens=200)
        return response.strip()
    
    def _identify_audience(self, chunks: List[str], metadata: Optional[VideoMetadata]) -> str:
        """识别目标受众"""
        text = "\n".join(chunks)
        
        prompt = f"""识别以下视频的目标受众。

{self._get_metadata_context(metadata)}

{self._get_tags_context(metadata)}

转录文本:
{text[:10000]}

请用一句话描述目标受众:
例如: "河北省高三学生及家长，关注高考志愿填报和大学选择"

请只输出标准 JSON，所有属性名必须用英文双引号包裹，不要用 markdown 代码块。"""
        
        response = self._call_chat(prompt, max_tokens=200)
        return response.strip()
    
    # ── 工具方法 ──────────────────────────────
    def _split_text(self, text: str, max_chars: int = 10000) -> List[str]:
        """分割长文本为块"""
        if len(text) <= max_chars:
            return [text]
        
        # 按段落分割
        paragraphs = text.split("\n")
        chunks = []
        current = ""
        
        for para in paragraphs:
            if len(current) + len(para) > max_chars:
                if current:
                    chunks.append(current)
                current = para
            else:
                current += "\n" + para if current else para
        
        if current:
            chunks.append(current)
        
        return chunks
    
    def _call_chat(self, prompt: str, max_tokens: int = 2000) -> str:
        """调用 Chat API，带指数退避重试（仅重试瞬态错误）"""
        last_err = None
        for attempt in range(3):
            try:
                response = self.client.chat.completions.create(
                    model=self.config.openai.model,
                    messages=[
                        {"role": "system", "content": "You are a professional video content analyst and knowledge extraction expert."},
                        {"role": "user", "content": prompt},
                    ],
                    max_tokens=max_tokens,
                    temperature=0.3,
                )
                return response.choices[0].message.content or ""
            except BadRequestError as e:
                console.print(f"  [red]Chat API 请求错误 (不重试，可能是 API Key 无效): {e}[/red]")
                raise AnalysisError(f"Chat API 请求错误: {e}")
            except (APIConnectionError, APITimeoutError, RateLimitError) as e:
                last_err = e
                wait = 2 ** attempt
                console.print(f"  [yellow]Chat API 瞬态错误 (第{attempt + 1}次重试，等待 {wait}s): {e}[/yellow]")
                sleep(wait)
            except Exception as e:
                console.print(f"  [red]Chat API 未知错误: {e}[/red]")
                raise AnalysisError(f"Chat API 错误: {e}")
        raise AnalysisError(f"Chat API 失败 (已重试 3 次): {last_err}") from last_err
    def _call_chat_json(self, prompt: str, max_tokens: int = 2000) -> list | dict:
        """调用 Chat API 并解析 JSON 响应，带指数退避重试"""
        last_err = None
        response_content = ""
        for attempt in range(3):
            try:
                response = self.client.chat.completions.create(
                    model=self.config.openai.model,
                    messages=[
                        {"role": "system", "content": "You are a precise JSON output engine. Always output valid JSON."},
                        {"role": "user", "content": prompt},
                    ],
                    max_tokens=max_tokens,
                    temperature=0.1,
                )
                response_content = response.choices[0].message.content or ""
                
                json_match = re.search(r'\[.*\]|\{.*\}', response_content, re.DOTALL)
                if json_match:
                    return safe_json_parse(json_match.group())
                
                return safe_json_parse(response_content)
            except BadRequestError as e:
                console.print(f"  [red]JSON API 请求错误 (不重试): {e}[/red]")
                raise AnalysisError(f"JSON API 请求错误: {e}")
            except json.JSONDecodeError as e:
                last_err = e
                if attempt < 1:
                    console.print(f"  [yellow]JSON 解析失败，重试: {e}[/yellow]")
                    sleep(1)
                else:
                    break
            except (APIConnectionError, APITimeoutError, RateLimitError) as e:
                last_err = e
                wait = 2 ** attempt
                console.print(f"  [yellow]JSON API 瞬态错误 (第{attempt + 1}次重试，等待 {wait}s): {e}[/yellow]")
                sleep(wait)
            except Exception as e:
                console.print(f"  [red]JSON API 未知错误: {e}[/red]")
                raise AnalysisError(f"JSON API 错误: {e}")
        raise AnalysisError(f"JSON API 失败: {last_err}") from last_err
    def _get_metadata_context(self, metadata: Optional[VideoMetadata]) -> str:
        """生成元信息上下文"""
        if not metadata:
            return ""
        parts = []
        if metadata.author:
            parts.append(f"博主: {metadata.author}")
        if metadata.title:
            parts.append(f"标题: {metadata.title}")
        if metadata.duration_human:
            parts.append(f"时长: {metadata.duration_human}")
        if metadata.create_datetime:
            parts.append(f"发布时间: {metadata.create_datetime.strftime('%Y-%m-%d')}")
        return "视频信息: " + " | ".join(parts) if parts else ""
    
    def _get_tags_context(self, metadata: Optional[VideoMetadata]) -> str:
        """生成标签上下文"""
        if not metadata or not metadata.tags:
            return ""
        return f"视频标签: {', '.join(metadata.tags)}"
    
    def batch_analyze(
        self,
        transcripts: List[TranscriptResult],
        metadata_map: Dict[str, VideoMetadata],
    ) -> List[VideoAnalysis]:
        """批量分析多个视频"""
        analyses = []
        for t in transcripts:
            meta = metadata_map.get(t.video_id)
            try:
                analysis = self.analyze(t, meta)
                analyses.append(analysis)
            except Exception as e:
                console.print(f"  [red]分析失败 {t.video_id}: {e}[/red]")
                # 创建一个空的分析结果
                analyses.append(VideoAnalysis(video_id=t.video_id, summary=f"分析失败: {e}"))
        
        return analyses
