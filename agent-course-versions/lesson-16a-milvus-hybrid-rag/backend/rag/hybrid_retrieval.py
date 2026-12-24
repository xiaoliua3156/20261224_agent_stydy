"""在同一主题、发布状态范围内召回两路候选，再判断证据能否用于回答。"""

import json
import math
import re
from difflib import SequenceMatcher
from itertools import pairwise
from typing import Any

from api.schemas import KnowledgeChunk, KnowledgeHit, RetrievalPlan
from config.settings import (
    FINAL_TOP_K,
    LOW_CONFIDENCE_THRESHOLD,
    RECALL_LIMIT,
    SEMANTIC_ONLY_THRESHOLD,
)

from rag.index_cache import (
    KnowledgeIndex,
    acquire_knowledge_index,
    cache_key_for,
    cache_summary,
    read_retrieval_cache,
    write_retrieval_cache,
)
from rag.planning import is_realtime_business_query, normalize_query

# 宽泛大类词：只代表问题落在哪个业务大域，单独出现时不足以证明命中某一条具体规则，不能直接放宽证据门槛。
BROAD_TOPIC_KEYWORDS = frozenset(
    {
        "耳机",
        "售后",
        "活动",
        "优惠",
        "当前",
        "物流",
        "快递",
        "发货",
        "推荐",
        "退货",
        "退款",
    }
)
# 口水词、常见虚词与标点空白：先用分隔符切开，避免“怎么办？”“通常可以”碰巧凑满 3 个连续字符击穿高门槛。
LEXICAL_NOISE_RE = re.compile(
    r"[^\w\u4e00-\u9fff]+|请问|一下|帮我|告诉我|想知道|通常|一般|怎么(?:办|处理|弄|搞)?|"
    r"如何|什么|哪些|多少|多久|多长时间|能不能|可不可以|可以|是否|还能|还有|如果|或者|[吗呢啊呀吧的了在是]"
)


def has_lexical_evidence(query: str, chunk: KnowledgeChunk) -> bool:
    """用归一化原问核对高区分度业务词或去噪后的实质短语，防止泛词和口水词误降门槛。"""
    matched_specific = [
        term
        for term in chunk.keywords
        if term.lower() in query and term.lower() not in BROAD_TOPIC_KEYWORDS
    ]
    if matched_specific:
        return True
    matched_broad = {term.lower() for term in chunk.keywords if term.lower() in query}
    # 同时命中两个及以上不同业务词（例如“耳机”+“退货”），也可视作具备基本词面锚点。
    if len(matched_broad) >= 2:
        return True

    passage = (chunk.title + "\n" + chunk.text).lower()
    cleaned_passage = LEXICAL_NOISE_RE.sub("|", passage)
    for span in LEXICAL_NOISE_RE.split(query):
        # 关闭 autojunk，防止长规则文本（≥200 字）中高频汉字被 SequenceMatcher 当作垃圾字符跳过。
        if (
            len(span) >= 3
            and SequenceMatcher(None, span, cleaned_passage, autojunk=False).find_longest_match().size >= 3
        ):
            return True
    return False


def offline_recall(
    query: str, plan: RetrievalPlan, index: KnowledgeIndex
) -> tuple[dict[str, float], dict[str, float], dict[str, float]]:
    # 用可复现的双字特征和术语匹配演练聊天链路；真实中文 BM25 由 Milvus 执行。
    query_terms = set(pairwise(query))
    dense, keyword = {}, {}
    for chunk in index.chunks.values():
        if chunk.status == "expired" or (
            plan.allowed_topics and chunk.topic not in plan.allowed_topics
        ):
            continue
        text = chunk.title + chunk.text
        terms = set(pairwise(text))
        overlap = len(query_terms & terms)
        if overlap:
            dense[chunk.chunk_id] = overlap / math.sqrt(len(query_terms) * len(terms))
        matched = sum(term.lower() in query for term in chunk.keywords)
        if matched:
            keyword[chunk.chunk_id] = matched / (matched + 1)
    dense = dict(sorted(dense.items(), key=lambda item: item[1], reverse=True)[:RECALL_LIMIT])
    keyword = dict(sorted(keyword.items(), key=lambda item: item[1], reverse=True)[:RECALL_LIMIT])
    fused = {
        key: 0.65 * dense.get(key, 0) + 0.35 * keyword.get(key, 0)
        for key in dense.keys() | keyword.keys()
    }
    return fused, dense, keyword


def retrieve_knowledge(
    plan: RetrievalPlan, index: KnowledgeIndex | None = None
) -> tuple[list[KnowledgeHit], dict[str, Any]]:
    # 所有调用都先分流实时问题，冷启动时也不会因此建立索引或访问缓存。
    if is_realtime_business_query(plan.original_query):
        return [], {
            "realtime_gap": True,
            "index": None,
            "vector_backend": None,
            "vector_chunk_ids": [],
            "keyword_chunk_ids": [],
            "source_scores": {},
            "cache": cache_summary([], None, realtime=True),
        }

    # 仅在借用索引指针和读写缓存的瞬间持轻量状态锁；Embedding 与 Milvus 网络 I/O 全程无锁并发。
    with acquire_knowledge_index(index) as (active_index, generation):
        return _retrieve_from_index(plan, active_index, generation)


def _retrieve_from_index(
    plan: RetrievalPlan, index: KnowledgeIndex, generation: int
) -> tuple[list[KnowledgeHit], dict[str, Any]]:
    summary = index.published_summary()
    key = cache_key_for(plan, summary["version"])
    cached = read_retrieval_cache(key)
    if cached is not None:
        hits, debug = cached
        return hits, {**debug, "cache": {**debug["cache"], "cache_hit": True}}

    query = normalize_query(plan.original_query)
    if index.store:
        assert index.embeddings is not None
        expr = 'status in ["current", "reference"]'
        if plan.allowed_topics:
            expr += " and topic in " + json.dumps(plan.allowed_topics)
        dense_query = plan.rewritten_query
        if "qwen" in index.embeddings.model.lower():
            dense_query = f"Instruct: 检索与用户问题相关的小哲电商客服规则\nQuery: {dense_query}"
        vector = index.embeddings.embed_query(dense_query)
        result = index.store.search(query, vector, expr, RECALL_LIMIT)
        chunks = result.chunks_by_id
        fused = result.fused_scores
        dense = result.dense_scores
        # Milvus 原生 BM25 原始分无界（[0, +∞)），用 s / (s + 3) 饱和映射到 [0, 1)，约 1.545 分对应 0.34 词面门槛。
        keyword = {
            chunk_id: score / (score + 3)
            for chunk_id, score in result.bm25_scores.items()
            if score > 0
        }
    else:
        chunks = index.chunks
        fused, dense, keyword = offline_recall(query, plan, index)

    hits = []
    source_scores = {}
    for chunk_id in fused:
        chunk = chunks[chunk_id]
        vector_score = max(0.0, min(1.0, dense.get(chunk_id, 0)))
        keyword_score = keyword.get(chunk_id, 0)
        # 用原问核对高区分度发布词或去噪后的实质短语，避免改写补词、宽泛大类词或口水词误降门槛。
        text_match = has_lexical_evidence(query, chunk)
        # BM25 偶尔只匹配到常见单字。缺少词面证据时，保留高相似度的纯语义改述。
        calibrated = max(vector_score, keyword_score) if text_match else vector_score
        threshold = LOW_CONFIDENCE_THRESHOLD if text_match else SEMANTIC_ONLY_THRESHOLD
        # 课程重点：原始通道分决定能否引用。只在过门后用服务端融合分调整排序，
        # 展示的引用得分至少保留其过门阈值。
        score = calibrated
        if calibrated >= threshold:
            score = round(max(threshold, min(1.0, 0.75 * calibrated + 0.25 * fused[chunk_id])), 4)
        sources = [
            name
            for name, channel in (("vector", dense), ("keyword", keyword))
            if chunk_id in channel
        ]
        source_scores[chunk_id] = {
            "vector": vector_score,
            "keyword": keyword_score,
            "fusion": fused[chunk_id],
            "calibrated": calibrated,
            "final": score,
            "text_match": text_match,
            "threshold": threshold,
            "sources": sources,
        }
        if calibrated < threshold:
            continue
        hits.append(KnowledgeHit(chunk=chunk, score=score, sources=sources))
    hits.sort(key=lambda hit: (hit.score, fused[hit.chunk.chunk_id]), reverse=True)
    final = hits[:FINAL_TOP_K]
    debug = {
        "realtime_gap": False,
        "index": summary,
        "vector_backend": "milvus" if index.store else "offline_memory",
        "vector_chunk_ids": list(dense),
        "keyword_chunk_ids": list(keyword),
        "source_scores": source_scores,
        "cache": cache_summary(final, key),
    }
    if final:
        write_retrieval_cache(key, (final, debug), generation)
    return final, debug
