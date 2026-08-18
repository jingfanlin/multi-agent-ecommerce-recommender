"""DeepSeek 客户端封装。

未配置 API Key 时自动降级为 mock 模式,整条多 Agent 链路仍可完整跑通,
便于演示与调试时不被 API 阻塞。
"""

import json
import re
import time
from typing import Any

from config import (
    DEEPSEEK_API_KEY,
    DEEPSEEK_BASE_URL,
    DEEPSEEK_MODEL,
    LLM_ENABLED,
    LLM_MAX_RETRIES,
    LLM_TEMPERATURE,
    LLM_TIMEOUT,
)

_client = None


def is_mock_mode() -> bool:
    return not LLM_ENABLED


def _get_client():
    global _client
    if _client is None:
        from openai import OpenAI

        _client = OpenAI(
            api_key=DEEPSEEK_API_KEY,
            base_url=DEEPSEEK_BASE_URL,
            timeout=LLM_TIMEOUT,
        )
    return _client


def _call(system: str, user: str, json_mode: bool) -> str:
    client = _get_client()
    kwargs: dict[str, Any] = {
        "model": DEEPSEEK_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": LLM_TEMPERATURE,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    last_error: Exception | None = None
    for attempt in range(LLM_MAX_RETRIES + 1):
        try:
            response = client.chat.completions.create(**kwargs)
            return response.choices[0].message.content or ""
        except Exception as exc:  # 网络/限流/服务端错误统一重试
            last_error = exc
            if attempt < LLM_MAX_RETRIES:
                time.sleep(2**attempt)
    raise RuntimeError(f"DeepSeek 调用失败({LLM_MAX_RETRIES + 1} 次): {last_error}")


def chat_text(system: str, user: str, mock: str) -> str:
    """自由文本生成。mock 为未配置 key 时的兜底文案。"""
    if is_mock_mode():
        return mock
    try:
        return _call(system, user, json_mode=False).strip()
    except RuntimeError as exc:
        return f"{mock}\n\n(注:LLM 调用失败,已使用兜底内容。{exc})"


def chat_json(system: str, user: str, mock: dict) -> dict:
    """结构化输出。解析失败时回退到 mock,保证下游 Agent 不会崩。"""
    if is_mock_mode():
        return mock
    try:
        raw = _call(system, user, json_mode=True)
    except RuntimeError:
        return {**mock, "_llm_error": "调用失败,已降级为兜底结果"}

    parsed = _parse_json(raw)
    if parsed is None:
        return {**mock, "_llm_error": "返回内容非合法 JSON,已降级为兜底结果"}
    return parsed


def _parse_json(raw: str) -> dict | None:
    raw = raw.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    # 兜底:从 ```json``` 代码块或裸文本中抠出第一个 JSON 对象
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
    return None
