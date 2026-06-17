# ============================================
# vk-pipeline - 语音转录模块
# 支持 OpenAI Whisper (本地) / OpenAI API (在线)
# ============================================
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from time import sleep
from typing import List, Optional

from rich.console import Console

from src.config import get_config
from src.models import TranscriptResult, TranscriptSegment

console = Console()


class TranscriptionError(Exception):
    pass


class Transcriber:
    """
    语音转录器
    
    双模式:
    1. 本地 Whisper - 需要安装 openai-whisper + whisper 模型
    2. OpenAI API - 使用 Whisper API (whisper-1 模型)
    
    借鉴项目:
    - openai-whisper (开源语音识别)
    - faster-whisper (CTranslate2 加速版 whisper)
    """
    
    def __init__(self):
        self.config = get_config().openai
        self._whisper_available = False
        self._faster_whisper_available = False
        self._check_dependencies()
    
    def _check_dependencies(self) -> None:
        """检查依赖是否可用"""
        # 检查本地 Whisper
        try:
            import whisper
            self._whisper_available = True
            console.print(f"  [green]本地 Whisper 可用: {whisper.__version__}[/green]")
        except ImportError:
            pass
        
        # 检查 faster-whisper
        try:
            import faster_whisper
            self._faster_whisper_available = True
            console.print(f"  [green]Faster Whisper 可用[/green]")
        except ImportError:
            pass
    
    def transcribe(
        self,
        video_path: str | Path,
        method: str = "auto",
        language: str = "zh",
    ) -> TranscriptResult:
        """
        转录视频音频
        
        Args:
            video_path: 视频文件路径
            method: 转录方式 - "whisper" (本地), "api" (OpenAI API), "auto" (自动选择)
            language: 语言代码 (zh, en, auto)
        
        Returns:
            TranscriptResult 包含转录片段
        """
        video_path = Path(video_path)
        if not video_path.exists():
            raise TranscriptionError(f"文件不存在: {video_path}")
        
        # 确定方法
        if method == "auto":
            if self._faster_whisper_available:
                method = "faster_whisper"
            elif self._whisper_available:
                method = "whisper"
            else:
                method = "api"
        
        if method in ("whisper", "faster_whisper"):
            return self._transcribe_local(video_path, language)
        elif method == "api":
            return self._transcribe_api(video_path, language)
        else:
            raise TranscriptionError(f"未知转录方法: {method}")
    
    def _extract_audio(self, video_path: Path, output_path: Path) -> Path:
        """从视频中提取音频为 WAV 格式"""
        if output_path.exists():
            return output_path
        
        console.print(f"  [blue]提取音频: {video_path.name}[/blue]")
        
        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_path),
            "-vn",
            "-acodec", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            str(output_path),
        ]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300,
        )
        
        if result.returncode != 0:
            raise TranscriptionError(f"FFmpeg 失败: {result.stderr[:500]}")
        
        return output_path
    
    def _transcribe_local(self, video_path: Path, language: str) -> TranscriptResult:
        """使用本地 Whisper 转录"""
        if not self._whisper_available and not self._faster_whisper_available:
            raise TranscriptionError(
                "本地 Whisper 不可用。安装: pip install openai-whisper 或使用 method='api'"
            )
        
        # 提取音频
        parent = video_path.parent
        audio_path = parent / f"{video_path.stem}_audio.wav"
        self._extract_audio(video_path, audio_path)
        
        try:
            if self._faster_whisper_available:
                return self._transcribe_faster_whisper(audio_path, language)
            else:
                return self._transcribe_openai_whisper(audio_path, language)
        finally:
            # 清理临时音频文件
            if audio_path.exists():
                audio_path.unlink(missing_ok=True)
    
    def _transcribe_openai_whisper(self, audio_path: Path, language: str) -> TranscriptResult:
        """使用 openai-whisper 转录"""
        import whisper
        
        console.print(f"  [blue]Whisper 转录中 (模型: {self.config.whisper_model})...[/blue]")
        
        model = whisper.load_model(self.config.whisper_model)
        result = model.transcribe(
            str(audio_path),
            language=language if language != "auto" else None,
            verbose=False,
        )
        
        segments = []
        full_text = ""
        for seg in result.get("segments", []):
            s = TranscriptSegment(
                start=seg["start"],
                end=seg["end"],
                text=seg["text"].strip(),
                confidence=seg.get("average_log_probability", 0),
            )
            segments.append(s)
            full_text += seg["text"]
        
        return TranscriptResult(
            video_id=audio_path.stem.replace("_audio", ""),
            segments=segments,
            full_text=full_text.strip(),
            language=result.get("language", language),
            model_used=f"whisper-{self.config.whisper_model}",
        )
    
    def _transcribe_faster_whisper(self, audio_path: Path, language: str) -> TranscriptResult:
        """使用 faster-whisper 转录（更快速、内存占用更低）"""
        from faster_whisper import WhisperModel
        
        console.print(f"  [blue]Faster Whisper 转录中...[/blue]")
        
        model_size = self.config.whisper_model
        model = WhisperModel(model_size, device="cpu", compute_type="float32")
        
        segments_gen, info = model.transcribe(
            str(audio_path),
            language=language if language != "auto" else None,
            beam_size=1,
        )
        
        segments = []
        full_text = ""
        for seg in segments_gen:
            s = TranscriptSegment(
                start=seg.start,
                end=seg.end,
                text=seg.text.strip(),
                confidence=getattr(seg, "average_confidence", None) or 0,
            )
            segments.append(s)
            full_text += seg.text
        
        return TranscriptResult(
            video_id=audio_path.stem.replace("_audio", ""),
            segments=segments,
            full_text=full_text.strip(),
            language=info.language,
            model_used=f"faster-whisper-{model_size}",
        )
    
    def _transcribe_api(self, video_path: Path, language: str, proxy: str | None = None) -> TranscriptResult:
        """使用 OpenAI Whisper API 转录，带错误处理"""
        from openai import OpenAI, BadRequestError, APIConnectionError, APITimeoutError, RateLimitError
        
        # 先提取音频
        parent = video_path.parent
        wav_path = parent / f"{video_path.stem}_audio.wav"
        self._extract_audio(video_path, wav_path)
        
        last_err = None
        try:
            for attempt in range(3):
                try:
                    client = OpenAI(
                        api_key=self.config.api_key,
                        base_url=self.config.base_url,
                    )

                    console.print(f"  [blue]OpenAI Whisper API 转录中...[/blue]")

                    with open(wav_path, "rb") as f:
                        response = client.audio.transcriptions.create(
                            model="whisper-1",
                            file=f,
                            language=language if language != "auto" else None,
                            response_format="verbose_json",
                            timestamp_granularities=["segment"],
                        )

                    segments = []
                    full_text = ""
                    for seg in response.segments:
                        s = TranscriptSegment(
                            start=seg["start"],
                            end=seg["end"],
                            text=seg["text"].strip(),
                            confidence=seg.get("confidence", 0),
                        )
                        segments.append(s)
                        full_text += seg["text"]

                    return TranscriptResult(
                        video_id=video_path.stem.replace("_audio", ""),
                        segments=segments,
                        full_text=full_text.strip(),
                        language=response.language,
                        model_used="whisper-1-api",
                    )
                except BadRequestError as e:
                    console.print(f"  [red]Whisper API 请求错误 (不重试): {e}[/red]")
                    raise TranscriptionError(f"Whisper API 请求错误: {e}")
                except (APIConnectionError, APITimeoutError, RateLimitError) as e:
                    last_err = e
                    wait = 2 ** attempt
                    console.print(f"  [yellow]Whisper API 瞬态错误 (第{attempt + 1}次重试，等待 {wait}s): {e}[/yellow]")
                    sleep(wait)
                except Exception as e:
                    console.print(f"  [red]Whisper API 错误: {e}[/red]")
                    raise TranscriptionError(f"Whisper API 错误: {e}")

            raise TranscriptionError(f"Whisper API 失败 (已重试 3 次): {last_err}") from last_err
        finally:
            if wav_path.exists():
                wav_path.unlink(missing_ok=True)
                wav_path.unlink(missing_ok=True)
    
    def get_transcript_status(self, video_path: str | Path) -> dict:
        """检查转录状态（是否已有转录结果）"""
        path = Path(video_path)
        video_id = path.stem.replace("_audio", "")
        
        config = get_config().output
        transcript_file = config.transcript_dir / f"{video_id}.json"
        
        if transcript_file.exists():
            return {
                "has_transcript": True,
                "path": str(transcript_file),
            }
        return {"has_transcript": False}