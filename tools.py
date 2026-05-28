"""Worker Agent 所需的精简本地工具 —— 无 MCP / LangChain 依赖。"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# 工具注册
# ---------------------------------------------------------------------------

def list_tools() -> list[dict[str, Any]]:
    """返回 OpenAI function-calling 格式的工具列表。"""
    return [
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "description": "读取文件内容（前 4000 字符）",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "文件路径"}
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_directory",
                "description": "列出目录内容",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "目录路径"}
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_files",
                "description": "递归搜索文件（glob 模式）",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "pattern": {"type": "string", "description": "glob 模式，如 *.py"},
                        "directory": {"type": "string", "description": "搜索目录"},
                    },
                    "required": ["pattern"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "run_shell",
                "description": "执行 shell 命令并返回输出",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "command": {"type": "string", "description": "要执行的命令"},
                        "cwd": {"type": "string", "description": "工作目录（可选）"},
                    },
                    "required": ["command"],
                },
            },
        },
    ]


def execute(name: str, args: dict[str, Any]) -> str:
    if name == "read_file":
        return _read_file(str(args.get("path", "")))
    if name == "list_directory":
        return _list_directory(str(args.get("path", "")))
    if name == "search_files":
        return _search_files(str(args.get("pattern", "")), str(args.get("directory", ".")))
    if name == "run_shell":
        return _run_shell(str(args.get("command", "")), args.get("cwd"))
    return f"错误：未知工具「{name}」"


# ---------------------------------------------------------------------------
# 实现
# ---------------------------------------------------------------------------

def _read_file(path: str) -> str:
    try:
        p = Path(path).expanduser().resolve()
        if not p.is_file():
            return f"错误：文件不存在「{path}」"
        text = p.read_text(encoding="utf-8", errors="replace")[:4000]
        return text or "(空文件)"
    except Exception as exc:
        return f"读取失败：{exc}"


def _list_directory(path: str) -> str:
    try:
        p = Path(path).expanduser().resolve()
        if not p.is_dir():
            return f"错误：目录不存在「{path}」"
        items = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
        lines = []
        for item in items[:200]:
            suffix = "/" if item.is_dir() else ""
            lines.append(f"  {item.name}{suffix}")
        return "\n".join(lines) or "(空目录)"
    except Exception as exc:
        return f"列出目录失败：{exc}"


def _search_files(pattern: str, directory: str) -> str:
    try:
        base = Path(directory).expanduser().resolve()
        matches = sorted(base.rglob(pattern))[:50]
        lines = [str(m.relative_to(base)) for m in matches]
        return "\n".join(lines) or "(无匹配)"
    except Exception as exc:
        return f"搜索失败：{exc}"


def _run_shell(command: str, cwd: Any) -> str:
    try:
        proc = subprocess.run(
            command, shell=True,
            cwd=str(cwd) if cwd else None,
            capture_output=True, text=True, timeout=30,
            encoding="utf-8", errors="replace",
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        return out[:8000] or f"(exit {proc.returncode})"
    except subprocess.TimeoutExpired:
        return "错误：命令执行超时 (30s)"
    except Exception as exc:
        return f"执行失败：{exc}"
