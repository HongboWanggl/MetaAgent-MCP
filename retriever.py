"""
Skill 检索：基于 embedding 相似度匹配活跃 Skill。
"""

from __future__ import annotations

import logging
from typing import Any

from meta_agent.config import EMBEDDING_DEVICE, EMBEDDING_MODEL

_logger = logging.getLogger(__name__)

_SKILL_MAX_ACTIVE = 3
_SKILL_MAX_TOKENS_PER = 200

_embed_model: Any = None


def _get_embed_model() -> Any:
    global _embed_model
    if _embed_model is None:
        from sentence_transformers import SentenceTransformer
        _embed_model = SentenceTransformer(EMBEDDING_MODEL, device=EMBEDDING_DEVICE)
    return _embed_model


def embed_text(text: str) -> list[float]:
    try:
        return _get_embed_model().encode(text, normalize_embeddings=True).tolist()
    except Exception as exc:
        _logger.warning("Embedding failed: %s", exc)
        return []


def cosine_sim(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(x * x for x in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def retrieve_active_prose(
    query: str,
    *,
    max_skills: int = _SKILL_MAX_ACTIVE,
    max_tokens_per: int = _SKILL_MAX_TOKENS_PER,
) -> list[dict[str, str]]:
    """检索与 query 最相关的 active Skill 的 prose 摘要。"""
    from meta_agent.pool import STATUS_ACTIVE, get_skill_pool

    pool = get_skill_pool()
    active = pool.list_by_status(STATUS_ACTIVE)
    if not active:
        return []

    query_emb = embed_text(query)
    if not query_emb:
        active.sort(key=lambda s: s.updated_at, reverse=True)
        return [
            {"name": s.name, "prose": _truncate(s.prose, max_tokens_per)}
            for s in active[:max_skills]
        ]

    scored: list[tuple[float, Any]] = []
    for skill in active:
        if skill.description_embedding:
            sim = cosine_sim(query_emb, skill.description_embedding)
        else:
            sim = cosine_sim(query_emb, embed_text(skill.description))
        scored.append((sim, skill))
    scored.sort(key=lambda x: x[0], reverse=True)

    result: list[dict[str, str]] = []
    for sim, skill in scored[:max_skills]:
        if sim < 0.2:
            continue
        result.append({"name": skill.name, "prose": _truncate(skill.prose, max_tokens_per)})
    return result


def _truncate(text: str, max_tokens: int) -> str:
    limit = max_tokens * 2
    if len(text) <= limit:
        return text
    return text[:limit] + "\n…（已截断）"
