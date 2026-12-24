"""版本来自本课的完整语料与检索后端，缓存只保存通过证据门的检索结果。"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import RLock
from typing import Any, TypedDict

from api.schemas import KnowledgeChunk, KnowledgeHit, RetrievalPlan
from config.settings import load_course_env, offline_rag
from course_runtime.course_logging import log_course_event
from embeddings.client import course_embeddings
from langchain_openai import OpenAIEmbeddings

from rag.knowledge_base import load_knowledge_chunks
from rag.milvus_store import MilvusStore, content_hash
from rag.planning import normalize_query


class IndexSummary(TypedDict):
    version: str
    chunk_count: int
    collection_name: str | None
    sync_mode: str


@dataclass
class KnowledgeIndex:
    version: str
    chunks: dict[str, KnowledgeChunk]
    row_hashes: dict[str, str]
    store: MilvusStore | None
    embeddings: OpenAIEmbeddings | None
    sync_mode: str
    _active_readers: int = field(default=0, init=False, repr=False)
    _retired: bool = field(default=False, init=False, repr=False)
    _store_closed: bool = field(default=False, init=False, repr=False)

    def close_store(self) -> None:
        if self.store and not self._store_closed:
            self._store_closed = True
            self.store.close()

    def summary(self) -> IndexSummary:
        return {
            "version": self.version,
            "chunk_count": len(self.chunks),
            "collection_name": self.store.name if self.store else None,
            "sync_mode": self.sync_mode,
        }

    def published_summary(self) -> IndexSummary:
        summary = self.summary()
        if self.store:
            # 课程语料很小，查询主键和哈希就能发现其他实例增删或改写规则，无需重复计算向量。
            hashes = self.store.stored_hashes()
            summary["version"] = "idx-" + content_hash([self.store.name, hashes])[:12]
            summary["chunk_count"] = len(hashes)
        return summary


KNOWLEDGE_INDEX: KnowledgeIndex | None = None
RAG_RETRIEVAL_CACHE: dict[str, tuple[list[KnowledgeHit], dict[str, Any]]] = {}
# RELOAD_LOCK 只串行化冷启动建索引与 reload 同步；STATE_LOCK 只做微秒级指针切换与缓存读写，不阻塞检索网络 I/O。
RELOAD_LOCK = RLock()
STATE_LOCK = RLock()
_CACHE_GENERATION = 0


def chunk_row(chunk: KnowledgeChunk) -> dict[str, str]:
    # 将标题、人工标注关键词与正文拼入统一分词列，让中文 BM25 与向量两路共享完整业务词汇。
    search_text = f"{chunk.title}\n{' '.join(chunk.keywords)}\n{chunk.text}"
    return {
        "chunk_id": chunk.chunk_id,
        "title": chunk.title,
        "source": chunk.source_path,
        "section": chunk.section,
        "topic": chunk.topic,
        "status": chunk.status,
        "version": chunk.version,
        "content": chunk.text,
        "keywords_json": json.dumps(chunk.keywords, ensure_ascii=False),
        "search_text": search_text,
        "content_hash": content_hash([chunk.model_dump(), search_text]),
    }


def get_knowledge_index() -> KnowledgeIndex:
    with STATE_LOCK:
        if KNOWLEDGE_INDEX is not None:
            return KNOWLEDGE_INDEX
    with RELOAD_LOCK:
        with STATE_LOCK:
            if KNOWLEDGE_INDEX is not None:
                return KNOWLEDGE_INDEX
        return rebuild_knowledge_index()


@contextmanager
def acquire_knowledge_index(
    explicit_index: KnowledgeIndex | None = None,
) -> Iterator[tuple[KnowledgeIndex, int]]:
    """无阻塞借用当前活跃索引；若并发 reload 换下旧索引，等在途查询归零后再安全关闭旧连接。"""
    if explicit_index is not None:
        with STATE_LOCK:
            generation = _CACHE_GENERATION
        yield explicit_index, generation
        return

    current: KnowledgeIndex | None = None
    with STATE_LOCK:
        if KNOWLEDGE_INDEX is not None:
            current = KNOWLEDGE_INDEX
            current._active_readers += 1
            generation = _CACHE_GENERATION
    if current is None:
        get_knowledge_index()
        with STATE_LOCK:
            assert KNOWLEDGE_INDEX is not None
            current = KNOWLEDGE_INDEX
            current._active_readers += 1
            generation = _CACHE_GENERATION

    try:
        yield current, generation
    finally:
        should_close = False
        with STATE_LOCK:
            current._active_readers -= 1
            if current._retired and current._active_readers == 0:
                should_close = True
        if should_close:
            current.close_store()


def read_retrieval_cache(key: str) -> tuple[list[KnowledgeHit], dict[str, Any]] | None:
    with STATE_LOCK:
        return RAG_RETRIEVAL_CACHE.get(key)


def write_retrieval_cache(
    key: str,
    value: tuple[list[KnowledgeHit], dict[str, Any]],
    generation: int,
) -> None:
    with STATE_LOCK:
        # 仅当查询开始至今未发生过本地 reload 换代时才写回缓存，防止慢查询写回旧代次结果。
        if _CACHE_GENERATION == generation:
            RAG_RETRIEVAL_CACHE[key] = value


def rebuild_knowledge_index(chunks: list[KnowledgeChunk] | None = None) -> KnowledgeIndex:
    global KNOWLEDGE_INDEX, _CACHE_GENERATION
    with RELOAD_LOCK:
        load_course_env()
        if chunks is None:
            chunks = load_knowledge_chunks()
        rows = [chunk_row(chunk) for chunk in chunks]
        row_hashes = {row["chunk_id"]: row["content_hash"] for row in rows}
        store = embeddings = None
        sync_mode = "offline_memory"
        if not offline_rag():
            embeddings = course_embeddings()
            dimension = len(embeddings.embed_query("向量维度"))
            store = MilvusStore([embeddings.openai_api_base, embeddings.model], dimension)
            try:
                sync_mode = store.sync(rows, embeddings.embed_documents)
            except Exception:
                store.close()
                raise
        version = (
            "idx-" + content_hash([store.name if store else "offline_memory", row_hashes])[:12]
        )
        new_index = KnowledgeIndex(
            version=version,
            chunks={chunk.chunk_id: chunk for chunk in chunks},
            row_hashes=row_hashes,
            store=store,
            embeddings=embeddings,
            sync_mode=sync_mode,
        )
        should_close_previous = False
        with STATE_LOCK:
            previous = KNOWLEDGE_INDEX
            KNOWLEDGE_INDEX = new_index
            _CACHE_GENERATION += 1
            RAG_RETRIEVAL_CACHE.clear()
            if previous is not None:
                previous._retired = True
                should_close_previous = previous._active_readers == 0
        if previous is not None and should_close_previous:
            previous.close_store()
        log_course_event(
            "MILVUS_INDEX_SYNCED" if store else "OFFLINE_INDEX_BUILT",
            "本课知识索引已就绪",
            teaching=True,
            **new_index.summary(),
        )
        return new_index


def cache_key_for(plan: RetrievalPlan, version: str) -> str:
    """为检索计划和索引版本生成缓存 key。"""

    return content_hash(
        [
            version,
            plan.scene,
            plan.rewritten_query,
            sorted(plan.allowed_topics),
            normalize_query(plan.original_query),
        ]
    )[:16]


def cache_summary(
    hits: list[KnowledgeHit], cache_key: str | None, *, realtime: bool = False
) -> dict[str, Any]:
    """记录实时分流或证据门的结果，供调试后台解释缓存命中。"""
    if realtime:
        reason = "实时订单、物流、库存或退款进度不能缓存为知识库答案。"
    elif hits:
        reason = "检索结果通过置信度门，且只来自当前或参考状态的已发布知识，可以缓存。"
    else:
        reason = "尚未获得可验证的稳定知识命中，本轮不写入检索缓存。"
    return {
        "cacheable": bool(hits) and not realtime,
        "cache_key": cache_key,
        "cache_hit": False,
        "scope": "retrieval_hits_only",
        "reason": reason,
        "evidence": {
            "top_topic": hits[0].chunk.topic if hits else None,
            "top_score": hits[0].score if hits else None,
            "knowledge_statuses": list(dict.fromkeys(hit.chunk.status for hit in hits)),
        },
    }
