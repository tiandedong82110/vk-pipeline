# -*- coding: utf-8 -*-
"""
vk-pipeline - 抖音视频元信息提取器

支持三种数据源:
1. CloakBrowser Playwright - 隐身浏览器模式（默认）
2. 本地缓存目录 - 扫描 MP4 文件 + JSON 元数据
3. 已下载视频 - 从文件名/标题提取元信息

架构变更（2026-06-17）:
- 从 urllib 迁移为 CloakBrowser（Playwright 后端）
- 源码级 Chromium 指纹补丁，绕过反机器人检测
- 保留本地缓存/JSON 导入模式向后兼容
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
from pathlib import Path
from typing import Dict, List, Optional

from rich.console import Console

from src.config import get_config
from src.models import VideoMetadata

console = Console()


class DouyinAPIError(Exception):
    """API 错误"""
    pass


class DouyinExtractor:
    """
    抖音视频元信息提取器

    采用 CloakBrowser（隐身 Chromium）作为浏览器引擎，
    配合 Playwright API 实现高隐蔽性的抖音数据提取。
    """

    def __init__(self):
        self.config = get_config()
        self._cookie_str: Optional[str] = None
        self._use_cloak = self.config.cloakbrowser.enabled

    # ── CloakBrowser Playwright 集成 ──────────────────────────

    def _get_browser(self):
        """获取或创建 CloakBrowser 实例（Playwright 兼容）"""
        try:
            import certifi
            os.environ["SSL_CERT_FILE"] = certifi.where()
        except ImportError:
            pass

        launch_kwargs = {
            "headless": self.config.cloakbrowser.headless,
            "humanize": self.config.cloakbrowser.humanize,
        }

        if self.config.cloakbrowser.geoip:
            launch_kwargs["geoip"] = True

        if self.config.cloakbrowser.proxy:
            launch_kwargs["proxy"] = self.config.cloakbrowser.proxy

        try:
            from cloakbrowser import launch
            return launch(**launch_kwargs)
        except ImportError:
            raise DouyinAPIError(
                "cloakbrowser 未安装。运行: pip install cloakbrowser"
            )

    def _load_cookie(self) -> str:
        """加载 Douyin Cookie"""
        if self._cookie_str:
            return self._cookie_str

        cookie_path = Path(self.config.douyin.cookie_path)
        if not cookie_path.exists():
            raise DouyinAPIError(f"Cookie 文件不存在: {cookie_path}")

        with open(cookie_path, "r", encoding="utf-8") as f:
            cookies_list = json.load(f)

        cookie_parts = []
        now = time.time()
        for c in cookies_list:
            if isinstance(c, dict):
                name = c.get("name", "")
                value = c.get("value", "")
                expires = c.get("expires", 0)
                if expires and expires < now:
                    continue
                cookie_parts.append(f"{name}={value}")

        self._cookie_str = "; ".join(cookie_parts)
        return self._cookie_str

    def _make_page_request(
        self,
        url: str,
        headers: Dict[str, str],
        timeout: int = 30000,
    ) -> str:
        """通过 CloakBrowser Playwright 页面发起请求"""
        browser = None
        page = None
        try:
            browser = self._get_browser()
            page = browser.new_page()

            if headers:
                page.set_extra_http_headers(headers)

            cookie_str = self._load_cookie()
            if cookie_str:
                cookie_list = []
                for pair in cookie_str.split("; "):
                    if "=" in pair:
                        name, value = pair.split("=", 1)
                        cookie_list.append({
                            "name": name.strip(),
                            "value": value.strip(),
                            "domain": ".douyin.com",
                            "path": "/",
                        })
                if cookie_list:
                    page.context.add_cookies(cookie_list)

            response = page.goto(url, wait_until="domcontentloaded", timeout=timeout)
            page.wait_for_timeout(3000)
            html = page.content()
            return html

        finally:
            if page:
                try:
                    page.close()
                except Exception:
                    pass
            if browser:
                try:
                    browser.close()
                except Exception:
                    pass

    def _parse_api_response(self, html: str) -> dict:
        """从页面 HTML 中提取 JSON API 响应"""
        match = re.search(r'douyinRes\s*=\s*(\{.*?\});', html, re.DOTALL)
        if not match:
            match = re.search(r'window\.__INITIAL_STATE__\s*=\s*(\{.*?\});', html, re.DOTALL)

        if not match:
            raise DouyinAPIError(f"无法从页面中提取 API 响应: {html[:200]}")

        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError as e:
            raise DouyinAPIError(f"JSON 解析失败: {e}")

    def search_videos(
        self,
        keyword: str,
        author_name: str = "",
        count: int = 30,
        sort_type: int = 0,
    ) -> List[dict]:
        """搜索抖音视频（使用 CloakBrowser）"""
        encoded = urllib.parse.quote(keyword)
        url = (
            f"https://www.douyin.com/aweme/v1/web/search/item/"
            f"?keyword={encoded}"
            f"&search_channel=aweme_video_web"
            f"&search_source=aweme_video_recommend"
            f"&query_correct_type=1"
            f"&is_filter_search=0"
            f"&from_group_id="
            f"&offset=0"
            f"&count={count}"
            f"&sort_type={sort_type}"
            f"&publish_time=0"
            f"&filter_duration=0"
            f"&aid=6383"
        )

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            "Referer": "https://www.douyin.com/",
            "Accept": "application/json",
        }

        console.print(f"[blue]搜索视频: {keyword}[/blue]")
        html = self._make_page_request(url, headers)
        data = self._parse_api_response(html)
        items = data.get("data", [])

        if author_name:
            items = [
                it for it in items
                if it.get("aweme_info", {}).get("author", {}).get("nickname") == author_name
            ]

        console.print(f"  [green]找到 {len(items)} 条结果[/green]")
        return items

    def get_video_detail(self, aweme_id: str) -> Optional[VideoMetadata]:
        """获取单个视频详情（使用 CloakBrowser）"""
        url = f"https://www.douyin.com/aweme/v1/web/aweme/detail/?aweme_id={aweme_id}"

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": f"https://www.douyin.com/video/{aweme_id}",
            "Accept": "application/json",
        }

        console.print(f"[blue]获取视频详情: {aweme_id}[/blue]")
        html = self._make_page_request(url, headers)
        data = self._parse_api_response(html)

        aweme_data = data.get("aweme_info") or data.get("aweme_detail")
        if not aweme_data:
            console.print(f"  [red]未找到视频 {aweme_id}[/red]")
            return None

        return self._aweme_to_metadata(aweme_data, aweme_id)

    def _aweme_to_metadata(self, item: dict, aweme_id: str) -> VideoMetadata:
        """将 Aweme 数据转换为 VideoMetadata"""
        author = item.get("author", {})
        statistics = item.get("statistics", {})
        video_info = item.get("video", {})
        images = item.get("images", [])

        play_url = ""
        cover_url = ""

        if video_info.get("play_addr"):
            play_urls = video_info["play_addr"]
            if isinstance(play_urls, dict) and play_urls.get("url_list"):
                play_url = play_urls["url_list"][0]
            elif isinstance(play_urls, list) and len(play_urls) > 0:
                play_url = play_urls[0].get("url", "") if isinstance(play_urls[0], dict) else str(play_urls[0])

        if video_info.get("cover"):
            cover_urls = video_info["cover"]
            if isinstance(cover_urls, dict) and cover_urls.get("url_list"):
                cover_url = cover_urls["url_list"][0]
            elif isinstance(cover_urls, list) and len(cover_urls) > 0:
                cover_url = cover_urls[0].get("url", "") if isinstance(cover_urls[0], dict) else str(cover_urls[0])
        elif images and len(images) > 0:
            img_obj = images[0]
            if isinstance(img_obj, dict):
                url_list = img_obj.get("url_list", [])
                if url_list and isinstance(url_list[0], dict):
                    cover_url = url_list[0].get("url", "")
                elif url_list:
                    cover_url = url_list[0]

        if not play_url and images:
            play_url = images[0].get("url", "") if isinstance(images[0], dict) else str(images[0])

        tags = []
        for t in item.get("tag_list", []):
            if isinstance(t, dict) and t.get("name"):
                tags.append(t["name"])
            elif isinstance(t, str):
                tags.append(t)

        create_time = item.get("create_time", 0)
        if isinstance(create_time, str) and create_time.isdigit():
            create_time = int(create_time)

        return VideoMetadata(
            aweme_id=aweme_id,
            title=item.get("desc", ""),
            author=author.get("nickname", ""),
            author_id=author.get("uid") or item.get("author_id", item.get("uid", "")),
            cover_url=cover_url,
            play_url=play_url,
            duration_ms=item.get("duration_ms", item.get("duration", 0)),
            create_time=create_time,
            digg_count=statistics.get("digg_count", item.get("digg_count", 0)),
            comment_count=statistics.get("comment_count", item.get("comment_count", 0)),
            share_count=statistics.get("share_count", item.get("share_count", 0)),
            view_count=statistics.get("view_count", item.get("play_count", 0)),
            tags=tags,
            source="cloakbrowser",
        )

    def scan_local_videos(self, directory: str | Path) -> List[VideoMetadata]:
        """扫描本地视频目录"""
        dir_path = Path(directory)
        if not dir_path.exists():
            console.print(f"  [red]目录不存在: {dir_path}[/red]")
            return []

        videos = []
        for fp in dir_path.glob("*.mp4"):
            meta = self._parse_filename(fp)
            if meta:
                meta.local_path = str(fp)
                videos.append(meta)

        console.print(f"  [green]扫描到 {len(videos)} 个本地视频[/green]")
        return videos

    def _parse_filename(self, filepath: Path) -> Optional[VideoMetadata]:
        """从文件名提取 aweme_id"""
        stem = filepath.stem
        match = re.search(r"(\d{15,20})", stem)
        if match:
            aweme_id = match.group(1)
            return VideoMetadata(aweme_id=aweme_id, source="local_scan")
        return None

    def load_json_metadata(self, json_path: str | Path) -> List[VideoMetadata]:
        """从 JSON 文件加载视频元信息"""
        path = Path(json_path)
        if not path.exists():
            return []

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            items = data.get("data", [data])
        else:
            items = []

        metas = []
        for item in items:
            try:
                if not isinstance(item, dict):
                    continue

                aweme_id = (
                    item.get("aweme_id")
                    or item.get("id")
                    or item.get("unique_id", "")
                )
                if not aweme_id:
                    continue

                author = item.get("author", {})
                if isinstance(author, str):
                    author = {"nickname": author}
                elif not isinstance(author, dict):
                    author = {}

                statistics = item.get("statistics", {})
                if not isinstance(statistics, dict):
                    statistics = {}

                video_info = item.get("video", {})
                play_url = ""
                cover_url = ""

                if video_info:
                    if isinstance(video_info, dict):
                        if video_info.get("play_addr"):
                            pa = video_info["play_addr"]
                            if isinstance(pa, dict) and pa.get("url_list"):
                                play_url = pa["url_list"][0]
                            elif isinstance(pa, list) and pa:
                                play_url = pa[0] if isinstance(pa[0], str) else pa[0].get("url", "")
                        if video_info.get("cover"):
                            cv = video_info["cover"]
                            if isinstance(cv, dict) and cv.get("url_list"):
                                cover_url = cv["url_list"][0]
                            elif isinstance(cv, list) and cv:
                                cover_url = cv[0] if isinstance(cv[0], str) else cv[0].get("url", "")

                tags = []
                for t in item.get("tag_list", []):
                    if isinstance(t, dict) and t.get("name"):
                        tags.append(t["name"])
                    elif isinstance(t, str):
                        tags.append(t)

                create_time = item.get("create_time", 0)
                if isinstance(create_time, str) and create_time.isdigit():
                    create_time = int(create_time)

                meta = VideoMetadata(
                    aweme_id=str(aweme_id),
                    title=item.get("desc", item.get("title", "")),
                    author=author.get("nickname", ""),
                    author_id=author.get("uid", item.get("author_id", "")),
                    cover_url=cover_url,
                    play_url=play_url,
                    duration_ms=item.get("duration_ms", item.get("duration", 0)),
                    create_time=create_time,
                    digg_count=statistics.get("digg_count", item.get("digg_count", 0)),
                    comment_count=statistics.get("comment_count", item.get("comment_count", 0)),
                    share_count=statistics.get("share_count", item.get("share_count", 0)),
                    view_count=statistics.get("view_count", item.get("play_count", 0)),
                    tags=tags,
                    source="json_import",
                )
                metas.append(meta)
            except Exception:
                continue

        return metas

    def load_metadata_from_parent(self) -> List[VideoMetadata]:
        """从父目录加载已有的视频详情 JSON"""
        parent = Path(__file__).parent.parent.parent
        if not parent.exists():
            return []

        candidates = [
            "新视频详情_20260611.json",
            "缓存视频详情.json",
            "新视频详情_v2_20260611.json",
            "缓存视频详情_utf8_fixed.json",
        ]

        all_metas = []
        for name in candidates:
            fp = parent / name
            if fp.exists():
                try:
                    metas = self.load_json_metadata(fp)
                    all_metas.extend(metas)
                except Exception:
                    console.print(f"  [yellow]跳过无法解析的 JSON: {name}[/yellow]")

        if all_metas:
            all_metas = self.deduplicate(all_metas)

        return all_metas

    def merge_metadata_with_local(
        self,
        json_metas: List[VideoMetadata],
        local_videos: List[VideoMetadata],
    ) -> List[VideoMetadata]:
        """将 JSON 元信息与本地视频文件合并"""
        json_map = {m.aweme_id: m for m in json_metas}

        for local in local_videos:
            if local.aweme_id in json_map:
                json_meta = json_map[local.aweme_id]
                if json_meta.title and not local.title:
                    local.title = json_meta.title
                if json_meta.duration_ms:
                    local.duration_ms = json_meta.duration_ms
                if json_meta.create_time:
                    local.create_time = json_meta.create_time
                if json_meta.author and not local.author:
                    local.author = json_meta.author
                if json_meta.digg_count:
                    local.digg_count = json_meta.digg_count
                if json_meta.comment_count:
                    local.comment_count = json_meta.comment_count
                if json_meta.tags:
                    local.tags = json_meta.tags

        return local_videos

    def deduplicate(self, videos: List[VideoMetadata]) -> List[VideoMetadata]:
        """去重（基于 aweme_id）"""
        seen = set()
        unique = []
        for v in videos:
            if v.aweme_id not in seen:
                seen.add(v.aweme_id)
                unique.append(v)

        removed = len(videos) - len(unique)
        if removed > 0:
            console.print(f"  [yellow]去重移除 {removed} 个重复视频[/yellow]")
        return unique

    def deduplicate_with_file(self, videos: List[VideoMetadata]) -> List[VideoMetadata]:
        """基于本地文件去重"""
        seen_ids = set()
        seen_files = set()
        unique = []

        for v in videos:
            id_ok = v.aweme_id not in seen_ids
            file_ok = not v.local_path or v.local_path not in seen_files

            if id_ok or file_ok:
                if v.aweme_id:
                    seen_ids.add(v.aweme_id)
                if v.local_path:
                    seen_files.add(v.local_path)
                unique.append(v)

        return unique

    def get_all_known_ids(self, directories: List[str | Path] | None = None) -> set:
        """收集所有已知视频 ID"""
        known_ids = set()

        if directories:
            for d in directories:
                dir_path = Path(d)
                if not dir_path.exists():
                    continue
                for fp in dir_path.glob("*.mp4"):
                    meta = self._parse_filename(fp)
                    if meta and meta.aweme_id:
                        known_ids.add(meta.aweme_id)

                for jp in dir_path.glob("*.json"):
                    if "视频ID" in jp.stem or "id" in jp.stem.lower():
                        try:
                            metas = self.load_json_metadata(jp)
                            for m in metas:
                                if m.aweme_id:
                                    known_ids.add(m.aweme_id)
                        except Exception:
                            pass

        return known_ids