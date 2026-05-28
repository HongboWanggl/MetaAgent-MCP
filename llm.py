"""精简 LLMClient：直连 OpenAI 兼容 API，无 LangChain 依赖。"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

from meta_agent.config import LLM_API_BASE, LLM_API_KEY, LLM_MODEL, LLM_TEMPERATURE, LLM_TIMEOUT
from meta_agent.exceptions import RAGInitializationError

_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChatCompletionResult:
    content: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


class LLMClient:
    """无状态 HTTP 客户端（OpenAI 兼容 API）。"""

    def __init__(
        self,
        *,
        api_key: str = "",
        model: str = "",
        base_url: str = "",
        temperature: float | None = None,
        timeout: float | None = None,
    ) -> None:
        key = (api_key or LLM_API_KEY).strip()
        if not key:
            raise RAGInitializationError("API Key 为空")
        self._api_key = key
        self._model = (model or LLM_MODEL).strip()
        self._base_url = (base_url or LLM_API_BASE).rstrip("/")
        self._temperature = temperature if temperature is not None else LLM_TEMPERATURE
        self._timeout = timeout if timeout is not None else LLM_TIMEOUT

    @property
    def model(self) -> str:
        return self._model

    def invoke(self, messages: list[dict[str, Any]], *, tools: list[dict[str, Any]] | None = None) -> str:
        return self.complete(messages, tools=tools).content

    def complete(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatCompletionResult:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "temperature": self._temperature,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        url = f"{self._base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        try:
            resp = httpx.post(url, headers=headers, json=payload, timeout=self._timeout)
        except httpx.RequestError as exc:
            raise RAGInitializationError(f"LLM HTTP 请求失败: {exc}") from exc

        if resp.status_code >= 400:
            detail = resp.text[:500]
            raise RAGInitializationError(f"LLM API 错误 HTTP {resp.status_code}: {detail}")

        try:
            data = resp.json()
        except json.JSONDecodeError as exc:
            raise RAGInitializationError(f"LLM 响应非 JSON: {exc}") from exc

        return _parse_response(data)


def _parse_response(data: dict[str, Any]) -> ChatCompletionResult:
    choices = data.get("choices") or []
    if not choices:
        raise RAGInitializationError("LLM 响应缺少 choices")
    message = choices[0].get("message") or {}
    content = str(message.get("content") or "")
    tool_calls = _parse_tool_calls(message.get("tool_calls"))
    return ChatCompletionResult(content=content.strip(), tool_calls=tool_calls)


def _parse_tool_calls(raw: Any) -> list[dict[str, Any]]:
    if not raw or not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for tc in raw:
        if not isinstance(tc, dict):
            continue
        fn = tc.get("function") or {}
        if not isinstance(fn, dict):
            continue
        name = str(fn.get("name", "")).strip()
        if not name:
            continue
        args_raw = fn.get("arguments", "{}")
        if isinstance(args_raw, dict):
            args = args_raw
        else:
            try:
                args = json.loads(str(args_raw))
            except json.JSONDecodeError:
                args = {}
        out.append({"name": name, "args": args})
    return out
