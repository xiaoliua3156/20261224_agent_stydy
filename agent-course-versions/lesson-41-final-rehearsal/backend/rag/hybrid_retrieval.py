"""第 41 课共用的知识检索入口。在线使用 Milvus，离线演练复用本地字符向量。"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from itertools import pairwise
import logging
from threading import RLock
from typing import Any

import httpx
from api.schemas import Citation, Intent
from config.settings import (
    api_key_is_missing,
    embedding_model_name,
    load_course_env,
    offline_rag,
    openai_base_url,
)
from course_runtime.course_logging import LOGGER_NAME, log_course_event
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore
from state.session_state import COMMON_HIT_CACHE

from rag.documents import knowledge_documents, load_knowledge_citation
from rag.milvus_store import MilvusStore, content_hash

# RELOAD_LOCK 只串行化冷启动建索引与 reload 同步；STATE_LOCK 只保护微秒级指针切换与缓存读写，不阻塞网络 I/O；
# _CACHE_GENERATION 记录索引换代号，防止跨越 reload 的慢查询把旧代次结果写回缓存。
RELOAD_LOCK = RLock()
STATE_LOCK = RLock()
_CACHE_GENERATION = 0
RAG_RETRIEVAL_CACHE: dict[str, HybridRetrievalResult] = {}
_KNOWLEDGE_INDEX: KnowledgeIndex | None = None
logger = logging.getLogger(LOGGER_NAME)

DEFAULT_RERANK_INSTRUCTION = (
    "Given a customer-service query for XiaoZhe E-commerce, rank passages that directly support "
    "the answer higher. Prefer current policy, FAQ, shipping, after-sale, invoice, and promotion "
    "knowledge passages that match the user's exact business condition. Down-rank mismatched scenes "
    "and passages that cannot answer the current query."
)
LEXICAL_NOISE_RE = re.compile(
    r"[^\w\u4e00-\u9fff]+|请问|一下|帮我|告诉我|想知道|通常|一般|怎么(?:办|处理|弄|搞)?|"
    r"如何|什么|哪些|多少|多久|多长时间|能不能|可不可以|可以|是否|还能|还有|如果|或者|[吗呢啊呀吧的了在是]"
)
# 宽泛大类词：单独出现不足以证明命中具体条款，需同时命中两个及以上泛词才视作具备词面锚点。
BROAD_POLICY_TERMS = frozenset({"大促", "发票", "分期", "积分", "运费", "签收"})
SPECIFIC_POLICY_TERMS = frozenset(
    {
        "618",
        "满减",
        "300减40",
        "会员券",
        "金卡",
        "叠加",
        "电子发票",
        "抬头",
        "税号",
        "专票",
        "增值税",
        "信用卡",
        "免息",
        "包邮",
        "价保",
        "退差价",
        "质保",
        "维修",
        "24小时",
        "未发货",
        "七天",
        "7天",
        "无理由",
    }
)
SEMANTIC_ONLY_MIN_SCORE = 0.55


def has_lexical_evidence(query: str, text: str) -> bool:
    """精排降级时核对去噪后的实质词面重合，避免仅靠泛词或弱双塔余弦穿透 0.34 证据门。"""
    normalized_q = normalize_query(query)
    normalized_t = normalize_query(text)
    if any(term in normalized_q and term in normalized_t for term in SPECIFIC_POLICY_TERMS):
        return True
    matched_broad = {
        term for term in BROAD_POLICY_TERMS if term in normalized_q and term in normalized_t
    }
    if len(matched_broad) >= 2:
        return True
    cleaned_t = LEXICAL_NOISE_RE.sub("|", normalized_t)
    for span in LEXICAL_NOISE_RE.split(normalized_q):
        # 关闭 autojunk，防止长规则文本（≥200 字）中高频汉字被当作垃圾字符跳过。
        if (
            len(span) >= 3
            and SequenceMatcher(None, span, cleaned_t, autojunk=False).find_longest_match().size >= 3
        ):
            return True
    return False


@dataclass
class KnowledgeIndex:
    version: str
    vector_store: InMemoryVectorStore | MilvusStore
    embeddings: Embeddings
    citations: dict[str, Citation]
    row_hashes: dict[str, str]
    sync_mode: str
    documents: list[Document]
    embedding_mode: str
    _active_readers: int = field(default=0, init=False, repr=False)
    _retired: bool = field(default=False, init=False, repr=False)
    _store_closed: bool = field(default=False, init=False, repr=False)

    def close_store(self) -> None:
        if isinstance(self.vector_store, MilvusStore) and not self._store_closed:
            self._store_closed = True
            self.vector_store.close()


@dataclass
class HybridRetrievalResult:
    citations: list[Citation]
    debug: dict[str, Any]


class LocalTokenEmbeddings(Embeddings):
    """确定性字符/双字向量，只用于课程离线演示，不冒充商用语义 embedding。"""

    dimensions = 256

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        normalized = normalize_query(text)
        tokens = list(normalized)
        tokens.extend(left + right for left, right in pairwise(normalized))
        vector = [0.0] * self.dimensions
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            vector[int.from_bytes(digest[:2], "big") % self.dimensions] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]


def build_course_embeddings() -> tuple[Embeddings, str]:
    """在线默认使用真实语义 Embedding；离线替身必须由课程测试显式开启。"""
    load_course_env()
    if offline_rag():
        return LocalTokenEmbeddings(), "local_token_embedding_for_explicit_offline_course"

    api_key = os.getenv("AGENT_OPENAI_API_KEY")
    if api_key_is_missing(api_key):
        raise RuntimeError(
            "RAG 需要 AGENT_OPENAI_API_KEY；仅离线测试可显式设置 AGENT_COURSE_OFFLINE_RAG=1"
        )
    from langchain_openai import OpenAIEmbeddings

    model_name = embedding_model_name()
    return (
        OpenAIEmbeddings(
            model=model_name,
            api_key=api_key,
            base_url=openai_base_url(),
            request_timeout=30,
            max_retries=0,
            check_embedding_ctx_length=False,
        ),
        f"openai_compatible_embedding:{model_name}",
    )


def normalize_query(text: str) -> str:
    """把常见口语别名改写成知识文件里的稳定业务词。"""
    return (
        re.sub(r"\s+", "", text.lower())
        .replace("叠券", "叠加会员券")
        .replace("优惠卷", "优惠券")
        .replace("开票", "电子发票")
        .replace("退钱", "退款")
        .replace("那个", "")
        .replace("这个", "")
    )


def build_retrieval_plan(query: str, intent: Intent) -> dict[str, Any]:
    rewritten = normalize_query(query)
    domains = {
        "promotion_query": ["promotion_and_member_policy"],
        "faq_query": ["faq"],
        "refund_request": ["after_sale_policy"],
        "return_request": ["received_return_policy"],
    }.get(intent, [])
    plan = {
        "original_query": query,
        "rewritten_query": rewritten,
        "intent": intent,
        "knowledge_domains": domains,
        "reason": "口语归一后按 RoutePlan 知识域执行向量与关键词双路召回。",
    }
    log_course_event(
        "RAG_RETRIEVAL_PLAN",
        "RAG 检索计划已生成：先改写查询，再限定知识域",
        teaching=True,
        **plan,
    )
    return plan


def _log_index_reused(index: KnowledgeIndex) -> None:
    log_course_event(
        "RAG_INDEX_REUSED",
        "知识索引已复用，不再重复切块和生成 Embedding",
        teaching=True,
        index_version=index.version,
        chunk_count=len(index.documents),
        embedding_mode=index.embedding_mode,
    )


def _build_knowledge_index() -> KnowledgeIndex:
    chunks = knowledge_documents()
    rows = []
    citations = {}
    for chunk in chunks:
        metadata = chunk.metadata
        citations[metadata["policy_id"]] = load_knowledge_citation(metadata["filename"])
        rows.append(
            {
                "chunk_id": metadata["chunk_id"],
                "policy_id": metadata["policy_id"],
                "scene_key": metadata["scene_key"],
                "knowledge_domain": metadata["knowledge_domain"],
                "version": metadata["knowledge_version"],
                "source": metadata["source"],
                "title": metadata["title"],
                "content": chunk.page_content,
                "search_text": f"{metadata['title']}\n{chunk.page_content}",
                "content_hash": content_hash([metadata, chunk.page_content]),
            }
        )
    row_hashes = {row["chunk_id"]: row["content_hash"] for row in rows}
    embeddings, embedding_mode = build_course_embeddings()
    if offline_rag():
        vector_store = InMemoryVectorStore(embeddings)
        if chunks:
            vector_store.add_documents(chunks)
        sync_mode = "offline_memory"
        namespace = embedding_mode
    else:
        dimension = len(embeddings.embed_query("向量维度"))
        vector_store = MilvusStore([openai_base_url(), embedding_model_name()], dimension)
        try:
            sync_mode = vector_store.sync(rows, embeddings.embed_documents)
        except Exception:
            vector_store.close()
            raise
        namespace = vector_store.name
    fingerprint = content_hash([row_hashes, namespace])[:12]
    built = KnowledgeIndex(
        version=f"lesson41-idx-{fingerprint}",
        vector_store=vector_store,
        embeddings=embeddings,
        citations=citations,
        row_hashes=row_hashes,
        sync_mode=sync_mode,
        documents=chunks,
        embedding_mode=embedding_mode,
    )
    log_course_event(
        "RAG_INDEX_BUILT",
        "知识文件已切块并建立向量索引",
        teaching=True,
        index_version=built.version,
        sync_mode=sync_mode,
        chunk_count=len(chunks),
        chunk_size=220,
        chunk_overlap=30,
        embedding_mode=embedding_mode,
    )
    return built


def get_knowledge_index() -> tuple[KnowledgeIndex, bool]:
    """按真实 Markdown 内容构建一次切块和向量索引，后续请求复用。"""
    global _KNOWLEDGE_INDEX
    with STATE_LOCK:
        if _KNOWLEDGE_INDEX is not None:
            current = _KNOWLEDGE_INDEX
        else:
            current = None
    if current is not None:
        _log_index_reused(current)
        return current, True

    with RELOAD_LOCK:
        with STATE_LOCK:
            if _KNOWLEDGE_INDEX is not None:
                current = _KNOWLEDGE_INDEX
        if current is not None:
            _log_index_reused(current)
            return current, True
        built = _build_knowledge_index()
        with STATE_LOCK:
            _KNOWLEDGE_INDEX = built
        return built, False


@contextmanager
def acquire_knowledge_index() -> Iterator[tuple[KnowledgeIndex, bool, int]]:
    """无阻塞借用当前活跃索引；若并发 reload 换下旧索引，等在途查询归零后再关闭旧连接。"""
    global _KNOWLEDGE_INDEX
    current: KnowledgeIndex | None = None
    reused = True
    with STATE_LOCK:
        if _KNOWLEDGE_INDEX is not None:
            current = _KNOWLEDGE_INDEX
            current._active_readers += 1
            generation = _CACHE_GENERATION
    if current is None:
        with RELOAD_LOCK:
            with STATE_LOCK:
                if _KNOWLEDGE_INDEX is not None:
                    current = _KNOWLEDGE_INDEX
                    current._active_readers += 1
                    generation = _CACHE_GENERATION
            if current is None:
                built = _build_knowledge_index()
                reused = False
                with STATE_LOCK:
                    _KNOWLEDGE_INDEX = built
                    current = built
                    current._active_readers += 1
                    generation = _CACHE_GENERATION

    try:
        if reused:
            _log_index_reused(current)
        yield current, reused, generation
    finally:
        should_close = False
        with STATE_LOCK:
            current._active_readers -= 1
            if current._retired and current._active_readers == 0:
                should_close = True
        if should_close:
            current.close_store()


def retrieve_knowledge(query: str, intent: Intent, *, top_k: int = 4) -> HybridRetrievalResult:
    """执行 Query Rewrite、向量召回、关键词召回、合并重排和检索缓存。"""
    plan = build_retrieval_plan(query, intent)
    # 仅借用指针与读写缓存瞬间持轻量状态锁；Embedding、Milvus 与 Reranker 网络 I/O 全程无锁并发。
    with acquire_knowledge_index() as (index, index_cache_hit, generation):
        return _retrieve_from_index(query, plan, top_k, index, index_cache_hit, generation)


def _retrieve_from_index(
    query: str,
    plan: dict[str, Any],
    top_k: int,
    index: KnowledgeIndex,
    index_cache_hit: bool,
    generation: int,
) -> HybridRetrievalResult:
    milvus = index.vector_store if isinstance(index.vector_store, MilvusStore) else None
    version = index.version
    chunk_count = len(index.documents)
    if milvus is not None:
        # 本课的小集合用主键与哈希校验共享版本，其他实例发布后，同一问题也会重新召回。
        published = milvus.stored_hashes()
        version = "lesson41-idx-" + content_hash([published, milvus.name])[:12]
        chunk_count = len(published)
    cache_key = content_hash([version, plan["intent"], top_k, plan["rewritten_query"]])[:16]
    with STATE_LOCK:
        cached = RAG_RETRIEVAL_CACHE.get(cache_key)
    if cached is not None:
        log_course_event(
            "RAG_RETRIEVAL_CACHE_HIT",
            "相同索引、意图和改写查询命中检索缓存",
            teaching=True,
            cache_key=cache_key,
            index_version=version,
            hit_count=len(cached.citations),
        )
        return HybridRetrievalResult(
            citations=list(cached.citations),
            debug={**cached.debug, "retrieval_cache_hit": True, "index_cache_hit": True},
        )
    log_course_event(
        "RAG_RETRIEVAL_CACHE_MISS",
        "检索缓存未命中，开始执行双路召回",
        teaching=True,
        cache_key=cache_key,
        index_version=version,
        rewritten_query=plan["rewritten_query"],
    )

    domains = plan["knowledge_domains"]
    rewritten = plan["rewritten_query"]
    by_chunk = {doc.metadata["chunk_id"]: doc for doc in index.documents}
    if milvus is not None:
        expr = "knowledge_domain in " + json.dumps(domains) if domains else ""
        dense_query = rewritten
        if "qwen" in index.embedding_mode.lower():
            dense_query = f"Instruct: 检索与用户问题相关的小哲电商客服规则\nQuery: {rewritten}"
        vector = index.embeddings.embed_query(dense_query)
        result = milvus.search(
            rewritten,
            vector,
            expr,
            max(8, top_k),
            by_chunk,
            index.row_hashes,
        )
        by_chunk = result.chunks_by_id
        fused_scores = result.fused_scores
        dense = result.dense_scores
        # Milvus 原生 BM25 原始分无界（[0, +∞)），用 s / (s + 3) 饱和映射到 [0, 1)，与向量余弦尺度对齐。
        keyword = {
            key: score / (score + 3) for key, score in result.bm25_scores.items() if score > 0
        }
        mode = "milvus_native_hybrid"
    else:

        def in_scope(document: Document) -> bool:
            return not domains or document.metadata["knowledge_domain"] in domains

        pairs = index.vector_store.similarity_search_with_score(rewritten, k=top_k, filter=in_scope)
        dense = {doc.metadata["chunk_id"]: float(score) for doc, score in pairs}
        keyword = {}
        for key, doc in by_chunk.items():
            if in_scope(doc):
                score = _keyword_score(rewritten, doc.page_content)
                if score > 0:
                    keyword[key] = score
        fused_scores = {
            key: max(dense.get(key, 0), keyword.get(key, 0))
            for key in dense.keys() | keyword.keys()
        }
        mode = "langchain_inmemory_hybrid"

    # TracePanel 展示两路实际召回的规则，同一 policy_id 可以命中多个片段。
    def policy_scores(channel: dict[str, float]) -> dict[str, float]:
        scores: dict[str, float] = {}
        for key, value in channel.items():
            policy = by_chunk[key].metadata["policy_id"]
            scores[policy] = max(value, scores.get(policy, 0.0))
        return scores

    vector_scores = policy_scores(dense)
    keyword_scores = policy_scores(keyword)
    log_course_event(
        "RAG_DUAL_RECALL",
        "向量召回与关键词召回已分别完成",
        teaching=True,
        vector_candidates={key: round(value, 3) for key, value in vector_scores.items()},
        keyword_candidates={key: round(value, 3) for key, value in keyword_scores.items()},
        allowed_domains=sorted(domains),
    )

    # 线下引用整份策略，可合并多段证据；线上引用命中的远端片段，证据分必须来自同一段。
    if milvus is None:
        candidates = policy_scores(fused_scores)
        dense = vector_scores
        keyword = keyword_scores
    else:
        candidates = fused_scores

    ranked = []
    for key, fusion in candidates.items():
        vector_score = max(0.0, dense.get(key, 0.0))
        keyword_score = keyword.get(key, 0.0)
        sources = []
        if vector_score:
            sources.append("vector召回")
        if keyword_score:
            sources.append("keyword召回")
        passage_text = (
            f"{by_chunk[key].metadata.get('title', '')}\n{by_chunk[key].page_content}"
            if key in by_chunk
            else (index.citations[key].title + "\n" + index.citations[key].snippet if key in index.citations else "")
        )
        text_match = has_lexical_evidence(query, passage_text)
        agreement = 0.08 if len(sources) == 2 and text_match else 0.0
        # 课程重点：若商业 Reranker 未启用或降级，缺少实质词面依据且原始余弦未达 0.55 的弱邻近候选不得伪装成高分证据；
        # 若后续商业 Reranker 可用，它会直接读取全部候选原文并覆盖为 Cross-Encoder 相关性得分。
        semantic_gate_blocked = milvus is not None and not text_match and vector_score < SEMANTIC_ONLY_MIN_SCORE
        if semantic_gate_blocked:
            final = round(min(0.30, vector_score * 0.5), 3)
        else:
            final = min(1.0, (max(vector_score, keyword_score) if text_match else vector_score) + agreement)
        ranked.append(
            (
                final,
                fusion,
                key,
                {
                    "vector": round(vector_score, 3),
                    "keyword": round(keyword_score, 3),
                    "fusion": round(fusion, 3),
                    "final": round(final, 3),
                    "text_match": text_match,
                    "semantic_gate_blocked": semantic_gate_blocked,
                    "sources": sources,
                },
            )
        )
    # 先用绝对证据分排序，同分时由服务端融合分决胜，再取每份规则的最佳片段。
    ranked.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    source_scores: dict[str, dict[str, Any]] = {}
    citations: list[Citation] = []
    for _, _, key, scores in ranked:
        policy_id = by_chunk[key].metadata["policy_id"] if milvus else key
        if policy_id in source_scores:
            continue
        source_scores[policy_id] = scores
        if milvus:
            chunk = by_chunk[key]
            citation = citation_from_document(
                chunk, scores["final"], index.citations.get(policy_id)
            )
        else:
            citation = index.citations[policy_id].model_copy(update={"score": scores["final"]})
        citations.append(citation)
    # 先让精排模型看到宽召回候选，再由 FAQ 或活动分支决定是否有足够证据。
    rerank_mode = "lesson41_lightweight"
    rerank_degraded = False
    if milvus is not None and citations:
        ranked_citations, rerank_degraded = commercial_rerank(query, citations)
        if ranked_citations is not None:
            rerank_mode = "commercial_reranker"
            citations = ranked_citations
            for item in citations:
                policy_scores_entry = source_scores[item.metadata["policy_id"]]
                policy_scores_entry["final"] = item.score
                policy_scores_entry["semantic_gate_blocked"] = False
    citations = citations[:top_k]
    log_course_event(
        "RAG_FUSION_RANKED",
        "双路候选已融合并按最终得分排序",
        teaching=True,
        retrieval_mode=mode,
        rerank_mode=rerank_mode,
        rerank_degraded=rerank_degraded,
        top_k=top_k,
        candidates=source_scores,
        selected_policy_ids=[item.metadata["policy_id"] for item in citations],
    )
    result = HybridRetrievalResult(
        citations=citations,
        debug={
            "mode": mode,
            "rerank_mode": rerank_mode,
            "rerank_degraded": rerank_degraded,
            "collection_name": milvus.name if milvus is not None else None,
            "sync_mode": index.sync_mode,
            "embedding": index.embedding_mode,
            "plan": plan,
            "index_version": version,
            "index_chunk_count": chunk_count,
            "index_cache_hit": index_cache_hit,
            "retrieval_cache_hit": False,
            "cache_key": cache_key,
            "vector_policy_ids": list(vector_scores),
            "keyword_policy_ids": list(keyword_scores),
            "source_scores": source_scores,
        },
    )
    with STATE_LOCK:
        # 仅在索引代次未变、商业精排未发生异常降级且存在候选命中时写入缓存，避免把瞬时超时降级结果长期固化。
        if _CACHE_GENERATION == generation and not rerank_degraded and citations:
            RAG_RETRIEVAL_CACHE[cache_key] = result
    return result


def citation_from_document(chunk: Document, score: float, local: Citation | None) -> Citation:
    meta = chunk.metadata
    metadata = {
        key: meta[key]
        for key in (
            "chunk_id",
            "policy_id",
            "scene_key",
            "knowledge_domain",
            "knowledge_version",
            "cache_scope",
            "content_hash",
        )
        if key in meta
    }
    # 公共答案按整份 policy_id 缓存。分段引用只回答本次问题，以免覆盖同一规则的其他段。
    if local is None or chunk.page_content != local.snippet:
        metadata["cache_scope"] = "request_only"
    return Citation(
        source=meta["source"],
        title=meta["title"],
        snippet=chunk.page_content,
        score=score,
        retrieval_stage=meta.get("retrieval_stage"),
        metadata=metadata,
    )


def commercial_rerank(query: str, citations: list[Citation]) -> tuple[list[Citation] | None, bool]:
    """调用 Cross-Encoder (Qwen3-Reranker-8B) 精排候选；异常时显式记录降级告警，不静默吞错。"""
    enabled = os.getenv("AGENT_RAG_RERANK_ENABLED", "true").lower() in {"true", "1", "yes", "on"}
    key = os.getenv("AGENT_RAG_RERANK_API_KEY") or os.getenv("AGENT_OPENAI_API_KEY")
    if not enabled or api_key_is_missing(key) or os.getenv("AGENT_COURSE_DISABLE_LLM") == "1":
        return None, False
    base = os.getenv("AGENT_RAG_RERANK_BASE_URL") or openai_base_url()
    model_name = os.getenv("AGENT_RAG_RERANK_MODEL", "Qwen/Qwen3-Reranker-8B")
    instruction = os.getenv("AGENT_RAG_RERANK_INSTRUCTION", DEFAULT_RERANK_INSTRUCTION).strip()
    payload: dict[str, Any] = {
        "model": model_name,
        "query": query,
        "documents": [
            f"{item.title}\n{item.snippet}".strip() if item.title else item.snippet
            for item in citations
        ],
        "top_n": len(citations),
    }
    # Qwen3-Reranker 系列原生支持指令感知精排；若切换为其他精排模型则不附带 instruction 字段以免服务商拒收。
    if instruction and "qwen" in model_name.lower():
        payload["instruction"] = instruction
    try:
        response = httpx.post(
            f"{base.rstrip('/')}/rerank",
            headers={"Authorization": f"Bearer {key}"},
            timeout=12,
            json=payload,
        )
        response.raise_for_status()
        results = response.json()["results"]
        if sorted(item["index"] for item in results) != list(range(len(citations))):
            logger.warning(
                "商业精排返回索引不完整，已降级为本地词面与双通道校准",
                extra={"event_code": "RAG_RERANK_DEGRADED"},
            )
            return None, True
        ranked = [
            citations[item["index"]].model_copy(update={"score": float(item["relevance_score"])})
            for item in results
        ]
        return sorted(ranked, key=lambda item: item.score, reverse=True), False
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError) as exc:
        logger.warning(
            f"商业精排调用异常（{type(exc).__name__}），已降级为本地词面与双通道校准",
            extra={"event_code": "RAG_RERANK_DEGRADED"},
        )
        return None, True


def reset_hybrid_index_and_cache() -> None:
    global _KNOWLEDGE_INDEX, _CACHE_GENERATION
    with RELOAD_LOCK:
        load_knowledge_citation.cache_clear()
        load_course_env()
        new_index = None if offline_rag() else _build_knowledge_index()
        should_close_previous = False
        with STATE_LOCK:
            previous = _KNOWLEDGE_INDEX
            _KNOWLEDGE_INDEX = new_index
            _CACHE_GENERATION += 1
            RAG_RETRIEVAL_CACHE.clear()
            COMMON_HIT_CACHE.clear()
            if previous is not None:
                previous._retired = True
                should_close_previous = previous._active_readers == 0
        if previous is not None and should_close_previous:
            previous.close_store()


def _keyword_score(query: str, text: str) -> float:
    normalized_text = normalize_query(text)
    business_terms = {
        term
        for term in (
            "618",
            "大促",
            "满减",
            "300减40",
            "会员券",
            "金卡",
            "叠加",
            "电子发票",
            "发票",
            "专票",
            "增值税",
            "信用卡",
            "分期",
            "免息",
            "积分",
            "包邮",
            "运费",
            "价保",
            "退差价",
            "质保",
            "维修",
            "24小时",
            "退款",
            "未发货",
        )
        if term in query
    }
    chinese_bigrams = {
        query[index : index + 2]
        for index in range(max(0, len(query) - 1))
        if re.fullmatch(r"[\u4e00-\u9fff]{2}", query[index : index + 2])
    }
    terms = business_terms | chinese_bigrams | set(re.findall(r"[a-z0-9]+", query))
    matched = [term for term in terms if term in normalized_text]
    return round(min(1.0, len(matched) / max(1, len(terms)) + (0.15 if matched else 0.0)), 3)
