"""第 16a 课后端薄入口。

具体能力已经拆进业务模块；这里只做 FastAPI 装配。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from course_runtime.course_logging import configure_course_logging, course_access_log_enabled

configure_course_logging(Path(__file__).resolve().parent)

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from agents.customer_service_agent import Lesson16aAgent
from api.routes import create_router


def create_app() -> FastAPI:
    """创建 FastAPI 应用并挂载第 16a 课路由。"""
    app = FastAPI(title="Lesson 16a Xiaozhe Milvus Hybrid RAG")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(create_router(lambda: agent))
    return app


agent = Lesson16aAgent()
app = create_app()


if __name__ == "__main__":
    uvicorn.run(
        app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")), access_log=course_access_log_enabled(), log_config=None
    )
