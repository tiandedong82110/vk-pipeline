"""
安全 JSON 解析工具

提供 safe_json_parse 函数，用于处理 LLM 返回的不规范 JSON 文本：
1. 清除首尾空白
2. 移除 markdown 代码块标记
3. 尝试直接解析，失败时用正则补全属性名引号
4. 仍失败时抛出包含原始文本的清晰异常
"""
from __future__ import annotations

import json
import re


def safe_json_parse(text: str) -> object:
    """
    安全地解析可能带有 markdown 标记或缺少引号的 JSON 文本。

    Args:
        text: 从 LLM 返回的原始文本

    Returns:
        解析后的 Python 对象（dict / list / ...）

    Raises:
        json.JSONDecodeError: 所有解析尝试均失败时抛出
    """
    # 1. 清除首尾空白
    cleaned = text.strip()

    # 2. 移除 markdown 代码块标记 (```json ... ``` 或 ``` ... ```)
    cleaned = re.sub(
        r"^```(?:json|JSON)\s*\n?",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\n?\s*```$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )

    # 3. 尝试直接解析
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # 4. 正则补全属性名双引号：将非引号包裹的键名两侧加上双引号
    #    匹配模式：一个键名（不含空白和冒号），后跟可选空白和冒号
    quoted = re.sub(
        r'(?<=[{,])\s*([A-Za-z_\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff]*)\s*:',
        r' "\1":',
        cleaned,
    )
    try:
        return json.loads(quoted)
    except json.JSONDecodeError:
        pass

    # 5. 仍失败，抛出包含原始文本的异常
    preview = cleaned[:500] + ("..." if len(cleaned) > 500 else "")
    raise json.JSONDecodeError(
        f"JSON 解析失败，原始文本前 500 字符: {preview!r}",
        text,
        0,
    ) from None
