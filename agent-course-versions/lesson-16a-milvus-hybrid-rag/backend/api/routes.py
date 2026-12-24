"""FastAPI 路由层。"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter

from agents.customer_service_agent import Lesson16aAgent
from api.schemas import ChatRequest, ChatResponse
from config.settings import load_agent_capabilities
from rag.index_cache import rebuild_knowledge_index


def create_router(agent_provider: Callable[[], Lesson16aAgent]) -> APIRouter:
    """创建第 16a 课路由。"""

    router = APIRouter()

    @router.get("/health")
    def health() -> dict[str, str]:
        """返回轻量健康检查。"""

        return {"status": "ok", "lesson": "16a"}

    @router.get("/capabilities")
    def capabilities() -> dict[str, Any]:
        """返回调试后台能力声明。"""

        return load_agent_capabilities()

    @router.post("/knowledge/reload")
    def reload_knowledge() -> dict[str, Any]:
        """从本实例的知识文件同步集合，切换索引并清除旧检索缓存。"""
        index = rebuild_knowledge_index()
        return {"status": "ok", "lesson": "16a", "index": index.summary()}

    @router.post("/chat", response_model=ChatResponse)
    def chat(request: ChatRequest) -> ChatResponse:
        """把聊天请求交给 Agent 编排层。"""

        return agent_provider().chat(request)

    return router
