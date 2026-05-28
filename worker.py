"""
Worker Agent：在受限环境中测试 Skill。无 LangChain 依赖。
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any

_logger = logging.getLogger(__name__)


@dataclass
class TestResult:
    skill_name: str
    test_input: str
    passed: bool
    answer: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None


async def test_skill(
    skill_name: str,
    test_input: str,
    *,
    skill_prose: str = "",
) -> TestResult:
    """用 Worker Agent 测试一个 Skill。

    Args:
        skill_name: Skill 名称
        test_input: 测试用户输入
        skill_prose: Skill 的 prose（注入 system prompt）

    Returns:
        TestResult 含完整执行信息
    """
    return await asyncio.to_thread(_test_sync, skill_name, test_input, skill_prose)


def _test_sync(skill_name: str, test_input: str, skill_prose: str) -> TestResult:
    try:
        from meta_agent.config import LLM_API_BASE, LLM_API_KEY, LLM_MODEL
        from meta_agent.llm import LLMClient
        from meta_agent.pool import get_skill_pool
        from meta_agent.tools import execute as tool_execute, list_tools as tool_list

        pool = get_skill_pool()
        skill = pool.load(skill_name)
        if not skill:
            return TestResult(skill_name=skill_name, test_input=test_input, passed=False,
                              error=f"Skill {skill_name} 不存在")

        tools = tool_list()
        if not tools:
            return TestResult(skill_name=skill_name, test_input=test_input, passed=False,
                              error="没有可用工具")

        client = LLMClient(api_key=LLM_API_KEY, model=LLM_MODEL, base_url=LLM_API_BASE, temperature=0.2)

        system_text = (
            "你是 Worker Agent，当前处于 Skill 测试模式。\n"
            "你可以调用已注册的工具来完成测试任务。\n"
            "请严格按照以下 Skill 指导执行：\n\n"
            f"{skill_prose}\n\n"
            "## 规则\n"
            "- 严格遵循 Skill 指导中的步骤\n"
            "- 工具执行失败时，记录错误并尝试下一步\n"
            "- 最终用中文汇报执行结果"
        )

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_text},
            {"role": "user", "content": test_input},
        ]

        tool_records: list[dict[str, Any]] = []
        max_rounds = 3

        for _round in range(max_rounds):
            result = client.complete(messages, tools=tools)
            tool_calls = result.tool_calls

            if not tool_calls:
                if result.content.strip():
                    return TestResult(
                        skill_name=skill_name, test_input=test_input,
                        passed=False, answer=result.content,
                        tool_calls=tool_records,
                    )
                continue

            messages.append({"role": "assistant", "content": result.content or "",
                             "tool_calls": [{"id": f"c{i}", "type": "function",
                                             "function": {"name": tc["name"],
                                                          "arguments": json.dumps(tc["args"], ensure_ascii=False)}}
                                            for i, tc in enumerate(tool_calls)]})

            for i, tc in enumerate(tool_calls):
                name = tc["name"]
                args = tc.get("args", {})
                try:
                    output = tool_execute(name, args)
                except Exception as exc:
                    output = f"<error>{exc}</error>"
                tool_records.append({"tool": name, "input": args, "output": str(output)[:500]})
                messages.append({
                    "role": "tool",
                    "tool_call_id": f"c{i}",
                    "content": str(output),
                })

        return TestResult(
            skill_name=skill_name, test_input=test_input,
            passed=False, answer="（Worker Agent 未产出最终回答）",
            tool_calls=tool_records,
        )

    except Exception as exc:
        _logger.warning("Worker Agent test failed: %s", exc)
        return TestResult(skill_name=skill_name, test_input=test_input,
                          passed=False, error=str(exc))


def evaluate_result(result: TestResult, success_criteria: dict[str, Any]) -> bool:
    """检查测试结果是否符合成功条件。"""
    if result.error:
        return False

    checks: list[bool] = []

    keywords = success_criteria.get("answer_contains") or []
    for kw in keywords:
        checks.append(kw.lower() in result.answer.lower())

    required_tools = success_criteria.get("tool_called") or []
    if isinstance(required_tools, str):
        required_tools = [required_tools]
    called_names = [t.get("tool", "") for t in result.tool_calls]
    for tool_name in required_tools:
        checks.append(any(tool_name in name for name in called_names))

    return all(checks) if checks else bool(result.answer.strip())
