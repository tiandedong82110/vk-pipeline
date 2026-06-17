# ============================================
# vk-pipeline - 配置加载
# ============================================
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv

# ── 加载 .env ──────────────────────────────
_env_path = Path(__file__).parent.parent / ".env"
if _env_path.exists():
    load_dotenv(_env_path)


@dataclass
class OpenAIConfig:
    """OpenAI API 配置（兼容所有兼容端点）"""
    api_key: str = os.getenv("OPENAI_API_KEY", "")
    base_url: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    whisper_model: str = os.getenv("WHISPER_MODEL", "base")
    whisper_base_url: str = os.getenv("WHISPER_BASE_URL", os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"))


@dataclass
class DouyinConfig:
    """Douyin 爬虫配置"""
    cookie_path: str = os.getenv("DOUYIN_COOKIE_PATH", "")
    rate_limit_delay: float = float(os.getenv("RATE_LIMIT_DELAY", "1.0"))
    max_retries: int = int(os.getenv("MAX_RETRIES", "3"))




@dataclass
class CloakBrowserConfig:
    """CloakBrowser 配置"""
    enabled: bool = os.getenv("USE_CLOAK_BROWSER", "true").lower() == "true"
    humanize: bool = os.getenv("CLOAK_BROWSER_HUMANIZE", "true").lower() == "true"
    headless: bool = os.getenv("CLOAK_BROWSER_HEADLESS", "true").lower() == "true"
    geoip: bool = os.getenv("CLOAK_BROWSER_GEOIP", "false").lower() == "true"
    proxy: str = os.getenv("CLOAK_BROWSER_PROXY", "")


@dataclass
class OutputConfig:
    """输出目录配置"""
    base_dir: str = os.getenv("OUTPUT_DIR", "output")
    
    @property
    def raw_dir(self) -> Path:
        return Path(self.base_dir) / "raw"
    
    @property
    def transcript_dir(self) -> Path:
        return Path(self.base_dir) / "transcripts"
    
    @property
    def analysis_dir(self) -> Path:
        return Path(self.base_dir) / "analysis"
    
    @property
    def knowledge_dir(self) -> Path:
        return Path(self.base_dir) / "knowledge"
    
    @property
    def knowledge_graph_dir(self) -> Path:
        return Path(self.base_dir) / "knowledge_graph"
    
    @property
    def enhanced_dir(self) -> Path:
        return Path(self.base_dir) / "enhanced"
    
    @property
    def video_dir(self) -> Path:
        return Path(self.base_dir) / "videos"
    
    def ensure(self) -> None:
        """确保所有输出目录存在"""
        for d in [
            self.raw_dir,
            self.transcript_dir,
            self.analysis_dir,
            self.knowledge_dir,
            self.knowledge_graph_dir,
            self.enhanced_dir,
            self.video_dir,
        ]:
            d.mkdir(parents=True, exist_ok=True)


@dataclass
class PipelineConfig:
    """总配置"""
    openai: OpenAIConfig = field(default_factory=OpenAIConfig)
    douyin: DouyinConfig = field(default_factory=DouyinConfig)
    cloakbrowser: CloakBrowserConfig = field(default_factory=CloakBrowserConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    
    def ensure(self) -> None:
        self.output.ensure()


def get_config() -> PipelineConfig:
    """获取全局配置实例"""
    return PipelineConfig()
