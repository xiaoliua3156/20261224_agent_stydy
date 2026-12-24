"""第 16a 课只在同步或检索 Milvus 时创建在线 Embedding 客户端。"""

import os

from langchain_openai import OpenAIEmbeddings

from config.settings import DEFAULT_EMBEDDING_BASE_URL, DEFAULT_EMBEDDING_MODEL, api_key_is_missing


def course_embeddings() -> OpenAIEmbeddings:
    key = os.getenv("AGENT_OPENAI_API_KEY")
    if api_key_is_missing(key):
        raise RuntimeError(
            "请在 course.env 配置 AGENT_OPENAI_API_KEY。离线演练可设置 AGENT_COURSE_OFFLINE_RAG=1。"
        )
    return OpenAIEmbeddings(
        model=os.getenv("AGENT_EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL),
        base_url=os.getenv("AGENT_OPENAI_BASE_URL", DEFAULT_EMBEDDING_BASE_URL),
        api_key=key,
        request_timeout=30,
        max_retries=0,
        check_embedding_ctx_length=False,
    )
