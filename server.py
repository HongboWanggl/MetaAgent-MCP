"""
MCP Server：Meta-Agent 自进化插件（独立版）。

5 个 tool：generate_skill / refine_skill / evolve / audit_skill / refine_from_trace
"""

from __future__ import annotations

import asyncio
import json
import logging

import mcp.types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

_logger = logging.getLogger(__name__)

server = Server("meta_agent")


@server.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="generate_skill",
            description="分析 Agent 失败执行轨迹，从零生成新 Skill 资产（YAML）。含 prose、code_tools、test_cases。",
            inputSchema={
                "type": "object",
                "properties": {
                    "task": {"type": "string", "description": "原始用户任务"},
                    "trace_json": {"type": "string", "description": "执行轨迹 JSON"},
                },
                "required": ["task", "trace_json"],
            },
        ),
        types.Tool(
            name="refine_skill",
            description="根据失败轨迹修缮已有 Skill 的 prose 和 description。",
            inputSchema={
                "type": "object",
                "properties": {
                    "task": {"type": "string", "description": "原始用户任务"},
                    "trace_json": {"type": "string", "description": "执行轨迹 JSON"},
                    "existing_skill": {"type": "string", "description": "已有 Skill 的 YAML"},
                },
                "required": ["task", "trace_json", "existing_skill"],
            },
        ),
        types.Tool(
            name="evolve",
            description="完整 Evolution Loop：Meta-Agent 生成 → Worker 测试 → Overfit 审计 → 上线。",
            inputSchema={
                "type": "object",
                "properties": {
                    "task": {"type": "string", "description": "原始用户任务"},
                    "trace_json": {"type": "string", "description": "执行轨迹 JSON"},
                },
                "required": ["task", "trace_json"],
            },
        ),
        types.Tool(
            name="audit_skill",
            description="对指定 Skill 做独立过拟合审计，验证泛化性。",
            inputSchema={
                "type": "object",
                "properties": {
                    "skill_name": {"type": "string", "description": "要审计的 Skill 名称"},
                },
                "required": ["skill_name"],
            },
        ),
        types.Tool(
            name="refine_from_trace",
            description="从真实执行轨迹中提取被调用的 Skill，用 Meta-Agent 逐一修缮。",
            inputSchema={
                "type": "object",
                "properties": {
                    "task": {"type": "string", "description": "原始用户任务"},
                    "trace_json": {"type": "string", "description": "执行轨迹 JSON"},
                },
                "required": ["task", "trace_json"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    try:
        if name == "generate_skill":
            return await _generate(arguments)
        if name == "refine_skill":
            return await _refine(arguments)
        if name == "evolve":
            return await _evolve(arguments)
        if name == "audit_skill":
            return await _audit(arguments)
        if name == "refine_from_trace":
            return await _refine_from_trace(arguments)
        raise ValueError(f"unknown tool: {name}")
    except Exception as exc:
        _logger.warning("Meta-Agent tool '%s' failed: %s", name, exc)
        return [types.TextContent(type="text", text=f"执行失败：{exc}")]


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

async def _generate(args: dict) -> list[types.TextContent]:
    task = str(args.get("task", "")).strip()
    trace_json = str(args.get("trace_json", "")).strip()
    if not task or not trace_json:
        return [types.TextContent(type="text", text="错误：task 和 trace_json 不能为空")]

    from meta_agent.agent import generate_skill
    yaml_str = await generate_skill(task, trace_json)
    if not yaml_str:
        return [types.TextContent(type="text", text="（Meta-Agent 未产出有效 Skill YAML）")]
    return [types.TextContent(type="text", text=yaml_str)]


async def _refine(args: dict) -> list[types.TextContent]:
    task = str(args.get("task", "")).strip()
    trace_json = str(args.get("trace_json", "")).strip()
    existing = str(args.get("existing_skill", "")).strip()
    if not task or not trace_json or not existing:
        return [types.TextContent(type="text", text="错误：参数不能为空")]

    from meta_agent.agent import generate_skill
    yaml_str = await generate_skill(task, trace_json, existing_skill=existing)
    if not yaml_str:
        return [types.TextContent(type="text", text="（Meta-Agent 未产出有效 Skill YAML）")]
    return [types.TextContent(type="text", text=yaml_str)]


async def _evolve(args: dict) -> list[types.TextContent]:
    task = str(args.get("task", "")).strip()
    trace_json = str(args.get("trace_json", "")).strip()
    if not task or not trace_json:
        return [types.TextContent(type="text", text="错误：task 和 trace_json 不能为空")]

    from meta_agent.evolver import evolve_if_needed
    result = await evolve_if_needed(task, trace_json)
    if result is None:
        return [types.TextContent(type="text", text="（Evolution 未触发或失败）")]
    return [types.TextContent(type="text",
                              text=f"Skill 上线成功: {result.name} v{result.version} status={result.status}")]


async def _audit(args: dict) -> list[types.TextContent]:
    skill_name = str(args.get("skill_name", "")).strip()
    if not skill_name:
        return [types.TextContent(type="text", text="错误：skill_name 不能为空")]

    from meta_agent.pool import get_skill_pool
    from meta_agent.auditor import audit_skill

    pool = get_skill_pool()
    skill = pool.load(skill_name)
    if skill is None:
        return [types.TextContent(type="text", text=f"错误：Skill '{skill_name}' 不存在")]

    result = await audit_skill(skill, pool)
    if result.passed:
        return [types.TextContent(type="text",
                                  text=f"审计通过：{skill_name} 在 {len(result.test_inputs)} 个独立测试中全部通过")]
    return [types.TextContent(
        type="text",
        text=f"审计失败：{skill_name} 未通过 {len(result.failures)}/{len(result.test_inputs)} 个测试\n" +
             "\n".join(f"- {f}" for f in result.failures),
    )]


async def _refine_from_trace(args: dict) -> list[types.TextContent]:
    task = str(args.get("task", "")).strip()
    trace_json = str(args.get("trace_json", "")).strip()
    if not task or not trace_json:
        return [types.TextContent(type="text", text="错误：task 和 trace_json 不能为空")]

    import yaml as _yaml
    from meta_agent.pool import get_skill_pool
    from meta_agent.agent import generate_skill

    pool = get_skill_pool()

    try:
        data = json.loads(trace_json)
    except json.JSONDecodeError:
        return [types.TextContent(type="text", text="错误：trace_json 格式无效")]

    tools_data = data.get("tools") or {}
    calls = tools_data.get("calls") or []
    if not calls:
        return [types.TextContent(type="text", text="（trace 中无工具调用记录）")]

    refined: list[str] = []
    seen: set[str] = set()
    for call in calls:
        name = str(call.get("tool_name", "")).strip()
        if not name or name in seen:
            continue
        seen.add(name)

        skill_name = _resolve(name, pool)
        if skill_name is None:
            continue

        skill = pool.load(skill_name)
        if skill is None or skill.status != "active":
            continue

        existing = f"name: {skill.name}\ndescription: {skill.description}\nprose: |\n  {skill.prose}"
        new_yaml = await generate_skill(task, trace_json, existing_skill=existing)
        if not new_yaml:
            continue

        data_new = _yaml.safe_load(new_yaml)
        if isinstance(data_new, dict) and data_new.get("prose"):
            skill.prose = str(data_new["prose"])
            if data_new.get("description"):
                skill.description = str(data_new["description"])
            pool.save(skill)
            refined.append(f"{skill_name} v{skill.version}")

    if not refined:
        return [types.TextContent(type="text", text="（trace 中未找到可修缮的 Skill）")]
    return [types.TextContent(type="text", text="修缮完成:\n" + "\n".join(f"- {r}" for r in refined))]


def _resolve(tool_name: str, pool) -> str | None:
    if pool.exists(tool_name):
        return tool_name
    parts = tool_name.split("__", 1)
    if len(parts) == 2:
        if pool.exists(parts[0]):
            return parts[0]
        if pool.exists(parts[1]):
            return parts[1]
    return None


# ---------------------------------------------------------------------------
# entry
# ---------------------------------------------------------------------------

async def main() -> None:
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
