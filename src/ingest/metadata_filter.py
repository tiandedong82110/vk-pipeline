# -*- coding: utf-8 -*-
"""
metadata_filter - ?? yt-dlp ???????

? urls.json ???????? yt-dlp --dump-json ???????????
???????????? filtered_urls.json?
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

# -- ?? UTF-8 ?? --
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


# -- ?????? --
@dataclass
class FilterRule:
    """????????"""
    min_duration: float = 60.0
    max_duration: Optional[float] = None
    title_blacklist: List[str] = field(default_factory=list)
    desc_blacklist: List[str] = field(default_factory=list)
    whitelist_keywords: List[str] = field(default_factory=list)
    skip_with_subtitles: bool = False
    already_processed: List[str] = field(default_factory=list)
    request_delay: float = 2.0


# -- ??????? --
@dataclass
class RawMetadata:
    """yt-dlp dump-json ????????"""
    url: str = ""
    title: str = ""
    description: str = ""
    duration: float = 0.0
    subtitle_available: bool = False
    webpage_url: str = ""
    upload_date: str = ""
    extractor: str = ""
    view_count: int = 0
    raw: Dict[str, Any] = field(default_factory=dict)

    def check_title_blacklist(self, blacklist: List[str]) -> bool:
        if not blacklist:
            return False
        t = self.title.lower()
        return any(kw.lower() in t for kw in blacklist)

    def check_desc_blacklist(self, blacklist: List[str]) -> bool:
        if not blacklist:
            return False
        d = self.description.lower()
        return any(kw.lower() in d for kw in blacklist)

    def check_whitelist(self, keywords: List[str]) -> bool:
        if not keywords:
            return True
        t = self.title.lower()
        d = self.description.lower()
        return any(kw.lower() in t or kw.lower() in d for kw in keywords)


# -- JSON ???? --
def _safe_json_dumps(obj: Any) -> str:
    """????? JSON"""
    text = json.dumps(obj, ensure_ascii=False, indent=2)
    json.loads(text)  # ????
    return text


def _safe_json_loads(text: str) -> Any:
    """???? JSON????????"""
    import re
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json|JSON)\s*\n?", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\n?\s*```$", "", cleaned, flags=re.IGNORECASE)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    try:
        quoted = re.sub(
            r'(?<=[{,])\s*([A-Za-z_\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff]*)\s*:',
            r' "\1":',
            cleaned,
        )
        return json.loads(quoted)
    except json.JSONDecodeError as e:
        preview = cleaned[:500]
        raise json.JSONDecodeError(
            f"JSON ?????? 500 ??: {preview!r}", text, 0
        ) from e


# -- yt-dlp ????? --
def fetch_metadata(url: str, delay: float = 2.0) -> Optional[RawMetadata]:
    """? yt-dlp --dump-json ???? URL ????"""
    time.sleep(delay)
    try:
        result = subprocess.run(
            [
                "yt-dlp",
                "--dump-json",
                "--no-download",
                "--skip-download",
                "--write-subs",
                "--write-auto-subs",
                "--no-playlist",
                url,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
        if result.returncode != 0:
            err_msg = (result.stderr or "").strip()
            print(f"  [WARN] ???? [{url[:60]}...]: {err_msg[:200]}")
            return None

        raw_data = _safe_json_loads(result.stdout)
        if not isinstance(raw_data, dict):
            print(f"  [WARN] ?????: {url[:60]}")
            return None

        subtitles = raw_data.get("subtitles") or raw_data.get("automatic_captions") or {}
        has_subs = len(subtitles) > 0

        meta = RawMetadata(
            url=url,
            title=raw_data.get("title", ""),
            description=raw_data.get("description", ""),
            duration=float(raw_data.get("duration", 0) or 0),
            subtitle_available=has_subs,
            webpage_url=raw_data.get("webpage_url", url),
            upload_date=raw_data.get("upload_date", ""),
            extractor=raw_data.get("extractor", ""),
            view_count=int(raw_data.get("view_count", 0) or 0),
            raw=raw_data,
        )
        return meta

    except subprocess.TimeoutExpired:
        print(f"  [TIMEOUT] {url[:60]}")
        return None
    except Exception as exc:
        print(f"  [ERROR] [{url[:60]}...]: {exc}")
        return None


def fetch_all_metadata(
    urls: List[str],
    request_delay: float = 2.0,
) -> List[Optional[RawMetadata]]:
    """????????????????"""
    results: List[Optional[RawMetadata]] = []
    total = len(urls)
    for i, url in enumerate(urls, 1):
        print(f"  [{i}/{total}] ????: {url[:80]}...")
        meta = fetch_metadata(url, delay=request_delay)
        results.append(meta)
    return results


# -- ???? --
def apply_filters(
    metadatas: List[Optional[RawMetadata]],
    rules: FilterRule,
) -> Dict[str, Any]:
    """??????????????"""
    passed: List[RawMetadata] = []
    rejected_reasons: List[Dict[str, Any]] = []
    processed_set = set(rules.already_processed)

    for idx, meta in enumerate(metadatas, 1):
        if meta is None:
            rejected_reasons.append({
                "index": idx,
                "url": f"(???? #{idx})",
                "reason": "???????",
            })
            continue

        reasons = []

        if meta.url in processed_set or meta.webpage_url in processed_set:
            reasons.append("????????")

        if meta.duration < rules.min_duration:
            reasons.append(f"?? {meta.duration:.0f}s < ?? {rules.min_duration:.0f}s")
        if rules.max_duration and meta.duration > rules.max_duration:
            reasons.append(f"?? {meta.duration:.0f}s > ?? {rules.max_duration:.0f}s")

        if meta.check_title_blacklist(rules.title_blacklist):
            reasons.append("???????")
        if meta.check_desc_blacklist(rules.desc_blacklist):
            reasons.append("???????")

        if not meta.check_whitelist(rules.whitelist_keywords):
            reasons.append("?????????")

        if rules.skip_with_subtitles and meta.subtitle_available:
            reasons.append("???????")

        if reasons:
            rejected_reasons.append({
                "index": idx,
                "url": meta.url,
                "title": meta.title,
                "duration_s": meta.duration,
                "reasons": reasons,
            })
        else:
            passed.append(meta)

    report = {
        "total_input": len(metadatas),
        "metadata_fetched": sum(1 for m in metadatas if m is not None),
        "rejected_count": len(rejected_reasons),
        "passed_count": len(passed),
        "rejected_details": rejected_reasons,
        "passed_urls": [m.url for m in passed],
        "passed_metadata": [
            {
                "url": m.url,
                "title": m.title,
                "duration_s": m.duration,
                "description_preview": m.description[:200],
                "subtitle_available": m.subtitle_available,
                "extractor": m.extractor,
                "upload_date": m.upload_date,
                "view_count": m.view_count,
            }
            for m in passed
        ],
    }
    return report


# -- ??? --
def run(
    urls_file: str = "urls.json",
    output_file: str = "output/filtered_urls.json",
    rules: Optional[FilterRule] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """
    ??????? URL -> ???? -> ?? -> ???

    Args:
        urls_file:   ?? URL ???????JSON ???
        output_file: ??????
        rules:       ?????None ?????
        dry_run:     ?????????????
    """
    rules = rules or FilterRule()
    base = Path(urls_file)

    # 1) ?? URL ??
    print(f"[READ] ?? URL ??: {base}")
    text = base.read_text(encoding="utf-8")
    url_list = _safe_json_loads(text)
    if isinstance(url_list, dict) and "urls" in url_list:
        url_list = url_list["urls"]
    if len(url_list) > 0 and isinstance(url_list[0], dict) and "url" in url_list[0]:
        url_list = [item["url"] for item in url_list]
    urls: List[str] = [str(u).strip() for u in url_list if str(u).strip()]
    print(f"   ? {len(urls)} ? URL")

    if not urls:
        print("   [WARN] ??? URL????")
        return {"error": "no_urls"}

    # 2) ?????
    print(f"\n[FETCH] ???????...")
    metadatas = fetch_all_metadata(urls, request_delay=rules.request_delay)
    fetched = sum(1 for m in metadatas if m is not None)
    print(f"   ???? {fetched}/{len(metadatas)} ????\n")

    # 3) ????
    print("[FILTER] ??????...")
    report = apply_filters(metadatas, rules)

    # 4) ????
    output_path = Path(output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    output_data = {
        "filter_rules_applied": {
            "min_duration": rules.min_duration,
            "max_duration": rules.max_duration,
            "title_blacklist": rules.title_blacklist,
            "desc_blacklist": rules.desc_blacklist,
            "whitelist_keywords": rules.whitelist_keywords,
            "skip_with_subtitles": rules.skip_with_subtitles,
            "already_processed_count": len(rules.already_processed),
        },
        "summary": {
            "total_input": report["total_input"],
            "metadata_fetched": report["metadata_fetched"],
            "rejected_count": report["rejected_count"],
            "passed_count": report["passed_count"],
        },
        "results": report["passed_metadata"],
    }

    if not dry_run:
        text_out = _safe_json_dumps(output_data)
        output_path.write_text(text_out, encoding="utf-8")
        print(f"\n[OK] ?????: {output_path}")

    # 5) ????
    sep = "=" * 50
    print(f"\n{sep}")
    print("   ????")
    print(sep)
    print(f"   ?? URL ??:     {report['total_input']}")
    print(f"   ???????:    {report['metadata_fetched']}")
    print(f"   ???:            {report['rejected_count']}")
    print(f"   [PASS] ????:   {report['passed_count']}")
    print(sep)

    if report["rejected_details"]:
        print(f"\n[DETAIL] ????:")
        for item in report["rejected_details"][:10]:
            url_info = item.get("url", "")[:60]
            reason = item.get("reason", item.get("reasons", ["??"]))
            if isinstance(reason, list):
                reason = "; ".join(reason)
            print(f"   - [{url_info}] -> {reason}")
        if len(report["rejected_details"]) > 10:
            print(f"   ... ?? {len(report['rejected_details']) - 10} ?")

    return output_data


if __name__ == "__main__":
    urls_file = Path(__file__).resolve().parent.parent.parent / "urls.json"
    output_file = Path(__file__).resolve().parent.parent / "output" / "filtered_urls.json"
    run(urls_file=str(urls_file), output_file=str(output_file))
