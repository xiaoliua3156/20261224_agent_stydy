"""本课只读订单追问使用的共享会话记忆与本地审批状态。"""

from __future__ import annotations

from functools import lru_cache
import os
from typing import Any

from pydantic import BaseModel

from course_runtime.session_storage import SessionStorage


class OrderMemory(BaseModel):
    """本课只需保存上次经当前用户可信身份核实的订单号。"""

    last_order_id: str | None = None


@lru_cache(maxsize=4)
def _cached_order_memory_store(
    backend: str, namespace: str, ttl: str, redis_url: str
) -> SessionStorage[OrderMemory]:
    return SessionStorage(37, OrderMemory, backend=backend)


def order_memory_store(backend: str | None = None) -> SessionStorage[OrderMemory]:
    """按当前存储配置获取本课会话记忆实例，配置变更或测试切换环境时自动隔离。"""
    return _cached_order_memory_store(
        backend or os.getenv("AGENT_SESSION_MEMORY_BACKEND", "redis"),
        os.getenv("AGENT_SESSION_MEMORY_NAMESPACE", "course"),
        os.getenv("AGENT_SESSION_MEMORY_TTL_SECONDS", "1800"),
        os.getenv("AGENT_SESSION_REDIS_URL", "redis://127.0.0.1:6379/0"),
    )


order_memory_store.cache_clear = _cached_order_memory_store.cache_clear  # type: ignore[attr-defined]


def is_order_reference(message: str) -> bool:
    return any(term in message for term in ("刚才那个", "刚刚那个", "上一个订单"))


# 课程边界：高风险审批 checkpoint 与幂等记录在本课仍为进程内演示结构，与上方的 Redis 会话记忆分治。
WORKFLOW_CHECKPOINTS: dict[tuple[str, str], dict[str, Any]] = {}

SUBMITTED_ACTIONS: dict[str, dict[str, Any]] = {}
