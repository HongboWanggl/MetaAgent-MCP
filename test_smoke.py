"""
Meta-Agent 冒烟测试：验证 generate_skill 能否从模拟失败轨迹中生成有效 Skill YAML。

用法:
    python test_smoke.py
"""

import asyncio
import json
import sys
import yaml
from pathlib import Path

# 确保 meta_agent 包可导入
sys.path.insert(0, str(Path(__file__).resolve().parent))


from meta_agent.config import LLM_MODEL, LLM_API_KEY, validate

def check_env():
    """检查 API Key 是否配置。"""
    if not validate():
        print("[FAIL] 未设置 API Key。请设置 META_AGENT_API_KEY 或 OPENAI_API_KEY 环境变量。")
        print("  示例: set META_AGENT_API_KEY=sk-xxx  (Windows)")
        print("  示例: export META_AGENT_API_KEY=sk-xxx (Linux/Mac)")
        return False
    print(f"[OK] API Key 已配置 (model={LLM_MODEL})")
    return True


def make_mock_trace() -> str:
    """构造一段模拟的 Agent 失败轨迹。"""
    trace = {
        "query": "帮我找出桌面上的 Markdown 文件并统计行数",
        "session_id": "test-session",
        "tools": {
            "calls": [
                {
                    "tool_name": "list_directory",
                    "input": {"path": "/Users/test/Desktop"},
                    "output": "[SUCCESS] 目录包含: readme.md, notes.md, photo.jpg, data.csv",
                },
                {
                    "tool_name": "list_directory",
                    "input": {"path": "/Users/test/Desktop"},
                    "output": "[SUCCESS] 目录包含: readme.md, notes.md, photo.jpg, data.csv",
                },
                {
                    "tool_name": "search_files",
                    "input": {"query": "*.md"},
                    "output": "[FAILURE] 搜索超时",
                },
                {
                    "tool_name": "list_directory",
                    "input": {"path": "/Users/test/Desktop"},
                    "output": "[SUCCESS] 目录包含: readme.md, notes.md, photo.jpg, data.csv",
                },
                {
                    "tool_name": "read_file",
                    "input": {"path": "/Users/test/Desktop"},
                    "output": "[FAILURE] 路径是目录，无法读取",
                },
                {
                    "tool_name": "run_command",
                    "input": {"command": "wc -l /Users/test/Desktop/*.md"},
                    "output": "[FAILURE] 执行失败：命令不存在",
                },
            ]
        },
    }
    return json.dumps(trace, ensure_ascii=False, indent=2)


def validate_skill_yaml(yaml_str: str) -> dict:
    """验证 YAML 结构完整性。"""
    results = {"valid": False, "errors": [], "warnings": [], "data": None}

    if not yaml_str or not yaml_str.strip():
        results["errors"].append("YAML 为空")
        return results

    try:
        data = yaml.safe_load(yaml_str)
    except yaml.YAMLError as e:
        results["errors"].append(f"YAML 解析失败: {e}")
        return results

    if not isinstance(data, dict):
        results["errors"].append(f"YAML 不是 dict，而是 {type(data).__name__}")
        return results

    results["data"] = data

    # 必需字段
    for field in ["name", "description", "prose"]:
        if not data.get(field):
            results["errors"].append(f"缺少必需字段: {field}")

    if not data.get("test_cases"):
        results["warnings"].append("缺少 test_cases")
    elif not isinstance(data["test_cases"], list):
        results["errors"].append("test_cases 必须是列表")

    if not data.get("category"):
        results["warnings"].append("缺少 category")

    results["valid"] = len(results["errors"]) == 0
    return results


async def main():
    print("=" * 60)
    print("Meta-Agent 冒烟测试")
    print("=" * 60)

    # 1. 环境检查
    if not check_env():
        return

    # 2. 构造模拟失败轨迹
    trace = make_mock_trace()
    print(f"\n[INFO] 模拟失败轨迹已构造 ({len(trace)} 字符)")
    print(f"  任务: 统计桌面上 Markdown 文件的行数")
    print(f"  轨迹中工具调用次数: 6 (多次无效重试 + 失败)")

    # 3. 调用 generate_skill
    task = "统计桌面上所有 Markdown 文件的行数"
    print(f"\n[INFO] 正在调用 Meta-Agent generate_skill...")
    print(f"  模型: {LLM_MODEL}")

    from meta_agent.agent import generate_skill

    try:
        yaml_str = await generate_skill(task, trace)
    except Exception as e:
        print(f"\n[FAIL] generate_skill 抛出异常: {e}")
        import traceback
        traceback.print_exc()
        return

    if not yaml_str:
        print("\n[FAIL] Meta-Agent 返回空结果")
        return

    print(f"\n[OK] 生成成功，YAML 长度: {len(yaml_str)} 字符")

    # 4. 验证 YAML
    result = validate_skill_yaml(yaml_str)
    print(f"\n--- 生成的 YAML ---")
    print(yaml_str)
    print(f"--- YAML 结束 ---")

    print(f"\n--- 验证结果 ---")
    print(f"  有效: {result['valid']}")
    for e in result["errors"]:
        print(f"  [ERROR] {e}")
    for w in result["warnings"]:
        print(f"  [WARN] {w}")

    if result["data"]:
        d = result["data"]
        print(f"\n  Skill 名称: {d.get('name', 'N/A')}")
        print(f"  分类: {d.get('category', 'N/A')}")
        print(f"  描述: {d.get('description', 'N/A')[:80]}...")
        print(f"  Prose 长度: {len(d.get('prose', ''))} 字符")
        print(f"  测试用例数: {len(d.get('test_cases', []))}")
        print(f"  Code tools: {len(d.get('code_tools', []))}")

    if result["valid"]:
        print(f"\n{'=' * 60}")
        print("测试通过 — Meta-Agent 成功生成了有效的 Skill YAML")
        print(f"{'=' * 60}")
    else:
        print(f"\n{'=' * 60}")
        print("测试失败 — 生成的 YAML 不满足最小要求")
        print(f"{'=' * 60}")


if __name__ == "__main__":
    asyncio.run(main())
