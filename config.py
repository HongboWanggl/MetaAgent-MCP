"""Meta-Agent 配置：从环境变量或 .env 文件读取。"""

from __future__ import annotations

import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# LLM
LLM_API_KEY = os.getenv("META_AGENT_API_KEY") or os.getenv("OPENAI_API_KEY") or ""
LLM_MODEL = os.getenv("META_AGENT_MODEL") or os.getenv("LLM_MODEL") or "deepseek-chat"
LLM_MODEL_FAST = os.getenv("META_AGENT_MODEL_FAST") or os.getenv("LLM_MODEL_FAST") or ""
LLM_API_BASE = os.getenv("META_AGENT_API_BASE") or os.getenv("OPENAI_API_BASE") or "https://api.deepseek.com/v1"
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE") or "0.2")
LLM_TIMEOUT = float(os.getenv("META_AGENT_LLM_TIMEOUT") or "120.0")

# Skill 存储
SKILL_WORKSPACE = os.getenv("META_AGENT_WORKSPACE") or "workspace/skills"

# 嵌入模型（Skill 检索用）
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL") or "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DEVICE = os.getenv("EMBEDDING_DEVICE") or "cpu"


def validate() -> bool:
    """检查最小必需配置。"""
    return bool(LLM_API_KEY)
