"""基于真实 Markdown 知识文件的轻量混合检索与证据门禁。"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import hashlib
from itertools import pairwise
import json
import math
import os
from pathlib import Path
import re
from threading import RLock
from typing import Any

import yaml
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore

from api.schemas import Citation
from config.settings import load_course_env

KNOWLEDGE_DIR = Path(__file__).resolve().parents[1] / "knowledge"
MIN_EVIDENCE_SCORE = 0.36
UNPUBLISHED_CLAIM_TERMS = ("隐藏券", "火星会员", "内部暗券", "未发布", "隐藏发票", "特权暗码")
POLICY_QUESTION_CUES = (
    "优惠",
    "补贴",
    "满减",
    "活动",
    "大促",
    "618",
    "双11",
    "会员",
    "金卡",
    "银卡",
    "积分",
    "券",
    "折扣",
    "免单",
    "换新",
    "团购",
    "分期",
    "免息",
    "信用卡",
    "发票",
    "专票",
    "抬头",
    "税号",
    "报销",
    "发货",
    "邮费",
    "包邮",
    "运费",
    "关税",
    "价保",
    "退差价",
    "退货",
    "退款",
    "换货",
    "保修",
    "质保",
    "维修",
    "售后",
    "赔付",
    "补偿",
    "规则",
    "政策",
)
GREETING_ONLY_TERMS = {"你好", "您好", "在吗", "嗨", "hello", "hi", "谢谢", "感谢"}

_INDEX_LOCK = RLock()
_KNOWLEDGE_INDEX: KnowledgeIndex | None = None
RAG_RETRIEVAL_CACHE: dict[str, tuple[list[Citation], str]] = {}


@dataclass(frozen=True)
class KnowledgeIndex:
    """进程内知识索引快照，绑定文件内容哈希版本以便规则变更时自动失效旧缓存。"""

    version: str
    vector_store: InMemoryVectorStore
    documents: list[Document]
    citations_by_policy: dict[str, Citation]
    embedding_mode: str


@dataclass(frozen=True)
class PublicKnowledgeResult:
    """公共知识路径的检索与证据门裁决结果。"""

    matched: bool
    low_confidence: bool
    citations: list[Citation]
    answer: str
    index_version: str
    cacheable: bool = False
    policy_ids: tuple[str, ...] = ()
    retrieval_cache_hit: bool = False


class LocalTokenEmbeddings(Embeddings):
    """确定性字符与双字特征向量，在未配置远程向量服务或离线运行时提供本地语义通道。"""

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


def _api_key_is_missing(api_key: str | None) -> bool:
    if not api_key:
        return True
    return api_key.strip() in {
        "",
        "你的模型平台 Key",
        "your-api-key",
        "your_api_key",
        "YOUR_API_KEY",
        "sk-your-api-key",
        "sk-xxx",
        "替换成你的真实Key",
    }


def _build_embeddings() -> tuple[Embeddings, str]:
    """优先连接远程 Embedding 模型；未配置密钥或网络不可达时平滑回退本地特征向量。"""
    load_course_env()
    if os.getenv("AGENT_COURSE_DISABLE_LLM") == "1" or os.getenv("AGENT_COURSE_OFFLINE_RAG") == "1":
        return LocalTokenEmbeddings(), "local_token_embeddings"
    api_key = os.getenv("AGENT_OPENAI_API_KEY")
    if _api_key_is_missing(api_key):
        return LocalTokenEmbeddings(), "local_token_embeddings"
    try:
        from langchain_openai import OpenAIEmbeddings

        model_name = os.getenv("AGENT_EMBEDDING_MODEL", "Qwen/Qwen3-Embedding-8B")
        base_url = os.getenv("AGENT_OPENAI_BASE_URL", "https://api.siliconflow.cn/v1").rstrip("/")
        embeddings = OpenAIEmbeddings(
            model=model_name,
            api_key=api_key,
            base_url=base_url,
            request_timeout=15,
            max_retries=0,
            check_embedding_ctx_length=False,
        )
        # 建索引前做一次轻量连通性校验，网络不可达时平滑降级而不阻断主服务。
        embeddings.embed_query("小哲电商知识索引初始化")
        return embeddings, f"openai_compatible:{model_name}"
    except Exception:
        return LocalTokenEmbeddings(), "local_token_embeddings_fallback"


def normalize_query(text: str) -> str:
    """将常见客服口语归一为稳定业务术语，减少同义表达带来的召回偏差。"""
    return (
        re.sub(r"\s+", "", text.lower())
        .replace("叠券", "叠加会员券")
        .replace("叠用", "叠加")
        .replace("一起用", "叠加")
        .replace("优惠卷", "优惠券")
        .replace("专用发票", "专票")
        .replace("开票", "电子发票")
        .replace("保修", "质保")
        .replace("保价", "价保")
        .replace("邮费", "运费")
        .replace("退钱", "退款")
        .replace("七天", "7天")
    )


@lru_cache(maxsize=None)
def load_knowledge_citation(filename: str) -> Citation:
    """解析带 YAML frontmatter 的知识文件，保持引用元数据与正文同源。"""
    path = (KNOWLEDGE_DIR / filename).resolve()
    if path.parent != KNOWLEDGE_DIR:
        raise ValueError(f"Invalid knowledge filename: {filename}")
    raw = path.read_text(encoding="utf-8")
    frontmatter, separator, body = raw[4:].partition("\n---\n") if raw.startswith("---\n") else ("", "", "")
    if not separator:
        raise ValueError(f"Knowledge file missing YAML frontmatter: {path}")
    meta: dict[str, Any] = yaml.safe_load(frontmatter) or {}
    citation_meta = {
        "policy_id": str(meta["policy_id"]),
        "scene_key": str(meta["scene_key"]),
    }
    for key in ("knowledge_domain", "knowledge_version", "cache_scope"):
        if key in meta:
            citation_meta[key] = str(meta[key])
    return Citation(
        source=f"knowledge/{filename}",
        title=str(meta["title"]),
        snippet=body.strip(),
        score=float(meta["score"]),
        retrieval_stage=meta.get("retrieval_stage", "pre_retrieval"),
        metadata=citation_meta,
    )


def _build_index() -> KnowledgeIndex:
    documents: list[Document] = []
    citations_by_policy: dict[str, Citation] = {}
    fingerprints: list[str] = []
    for path in sorted(KNOWLEDGE_DIR.glob("*.md")):
        citation = load_knowledge_citation(path.name)
        meta = citation.metadata or {}
        policy_id = str(meta["policy_id"])
        citations_by_policy[policy_id] = citation
        search_text = f"{citation.title}\n{citation.snippet}"
        fingerprints.append(f"{path.name}:{hashlib.sha256(search_text.encode('utf-8')).hexdigest()[:12]}")
        documents.append(
            Document(
                page_content=search_text,
                metadata={**meta, "filename": path.name, "title": citation.title, "source": citation.source},
            )
        )
    embeddings, mode = _build_embeddings()
    store = InMemoryVectorStore(embeddings)
    if documents:
        store.add_documents(documents)
    version_hash = hashlib.sha256(json.dumps([fingerprints, mode]).encode("utf-8")).hexdigest()[:10]
    return KnowledgeIndex(
        version=f"idx-{version_hash}",
        vector_store=store,
        documents=documents,
        citations_by_policy=citations_by_policy,
        embedding_mode=mode,
    )


def get_knowledge_index() -> KnowledgeIndex:
    """获取或初始化进程内知识索引，避免每轮请求重复切块与向量化。"""
    global _KNOWLEDGE_INDEX
    with _INDEX_LOCK:
        if _KNOWLEDGE_INDEX is None:
            _KNOWLEDGE_INDEX = _build_index()
        return _KNOWLEDGE_INDEX


def _lexical_score(normalized_query: str, doc: Document, snippet_text: str) -> float:
    """基于规则正文双字重合度与关键业务区分词评分，防止精确业务词如 618、抬头被向量底噪稀释。"""
    content = normalize_query(snippet_text)
    q_bigrams = {left + right for left, right in pairwise(normalized_query)} if len(normalized_query) >= 2 else set()
    d_bigrams = {left + right for left, right in pairwise(content)} if len(content) >= 2 else set()
    if not q_bigrams or not d_bigrams:
        return 0.0
    overlap = len(q_bigrams & d_bigrams)
    base = overlap / max(5, len(q_bigrams))

    policy_id = str(doc.metadata.get("policy_id") or "")
    has_other_specialized_topic = any(
        t in normalized_query
        for t in ("信用卡", "分期", "免息", "花呗", "白条", "价保", "退差价", "发票", "专票", "抬头", "包邮", "运费", "质保", "维修", "多久发货", "发货时效")
    )
    bonus = 0.0
    if policy_id == "invoice_vat_special" and any(t in normalized_query for t in ("专票", "增值税", "企业资质", "开户行")):
        bonus += 0.34
    elif policy_id == "invoice_title_update" and any(t in normalized_query for t in ("抬头", "税号", "修改发票", "改发票", "重开")) and "专票" not in normalized_query:
        bonus += 0.32
    elif (
        policy_id == "invoice_issue"
        and "发票" in normalized_query
        and not any(t in normalized_query for t in ("抬头", "税号", "专票", "增值税"))
    ):
        bonus += 0.28
    elif policy_id == "installment_payment_rule" and any(t in normalized_query for t in ("信用卡", "分期", "免息", "花呗", "白条", "手续费")):
        bonus += 0.30
    elif (
        policy_id == "member_points_rule"
        and "积分" in normalized_query
        and (
            "信用卡" not in normalized_query
            or any(t in normalized_query for t in ("会员", "小哲", "抵扣", "过期", "有效期", "退回"))
        )
    ):
        bonus += 0.30
    elif policy_id == "price_protection_rule" and any(t in normalized_query for t in ("价保", "退差价", "降价", "买贵", "补差")):
        bonus += 0.30
    elif policy_id == "shipping_fee_rule" and any(t in normalized_query for t in ("包邮", "运费", "偏远地区", "往返运费")):
        bonus += 0.30
    elif policy_id == "quality_warranty_rule" and any(t in normalized_query for t in ("质保", "维修", "坏了", "无法开机", "故障", "充电异常")):
        bonus += 0.30
    elif policy_id == "promotion_618_stack_rule" and (
        any(t in normalized_query for t in ("满减", "300", "减40"))
        or (
            any(t in normalized_query for t in ("618", "大促"))
            and (
                any(t in normalized_query for t in ("叠加", "券", "折扣"))
                or (
                    any(t in normalized_query for t in ("活动规则", "什么活动", "哪些活动", "什么优惠", "哪些优惠"))
                    and not has_other_specialized_topic
                )
            )
        )
    ):
        bonus += 0.28
    elif policy_id == "member_coupon_gold_rule" and any(t in normalized_query for t in ("金卡", "会员券")):
        bonus += 0.28
    elif policy_id == "shipping_sla" and any(t in normalized_query for t in ("多久发货", "什么时候发", "发货时效", "几点发货", "现货", "预售", "安排发货")):
        bonus += 0.28
    elif policy_id == "return_after_delivery" and any(t in normalized_query for t in ("7天", "无理由", "签收", "退货")):
        bonus += 0.28
    elif policy_id == "refund_before_shipping" and any(t in normalized_query for t in ("未发货", "没发货", "退款")):
        bonus += 0.26
    return min(0.98, round(base + bonus, 3))


def retrieve_public_knowledge(user_message: str) -> PublicKnowledgeResult:
    """执行公共知识混合检索与证据门禁，只返回通过置信阈值的真实知识依据。"""
    cleaned = user_message.strip()
    normalized = normalize_query(cleaned)
    index = get_knowledge_index()

    if not normalized or normalized.rstrip("?？!！。，") in GREETING_ONLY_TERMS:
        return PublicKnowledgeResult(
            matched=False,
            low_confidence=False,
            citations=[],
            answer="",
            index_version=index.version,
        )

    # 对明确询问未发布或内部隐藏权益的请求，直接由证据门拦截并转保守兜底，避免近似召回误导。
    if any(term in normalized for term in UNPUBLISHED_CLAIM_TERMS):
        return PublicKnowledgeResult(
            matched=False,
            low_confidence=True,
            citations=[],
            answer="没有检索到小哲电商公司已发布的对应活动或权益规则，我不能编造未公开政策。建议以活动页与结算页展示为准，或转人工客服进一步核实。",
            index_version=index.version,
        )

    retrieval_cache_key = f"{index.version}:{normalized}"
    cached_retrieval = RAG_RETRIEVAL_CACHE.get(retrieval_cache_key)
    retrieval_cache_hit = cached_retrieval is not None
    if cached_retrieval is not None:
        selected, cached_version = cached_retrieval
    else:
        try:
            dense_pairs = index.vector_store.similarity_search_with_score(normalized, k=4)
            dense_by_policy = {
                str(doc.metadata["policy_id"]): max(0.0, min(1.0, float(score)))
                for doc, score in dense_pairs
            }
        except Exception:
            dense_by_policy = {}

        scored: list[tuple[float, float, Citation]] = []
        for doc in index.documents:
            policy_id = str(doc.metadata["policy_id"])
            base_citation = index.citations_by_policy[policy_id]
            lex = _lexical_score(normalized, doc, base_citation.snippet)
            vec = dense_by_policy.get(policy_id, 0.0)
            # 双路加权融合：语义向量必须配合一定词面或业务区分词支撑才能过门，避免高维余弦底噪误召回未收录问题。
            fused = round(max(lex, (0.45 * lex + 0.55 * vec) if lex >= 0.22 else 0.0), 3)
            if fused >= MIN_EVIDENCE_SCORE:
                scored.append((fused, lex, base_citation.model_copy(update={"score": round(min(0.99, fused), 3)})))

        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        selected = []
        if scored:
            top_score, _top_lex, top_citation = scored[0]
            selected.append(top_citation)
            top_domain = (top_citation.metadata or {}).get("knowledge_domain")
            asks_stacking = any(t in normalized for t in ("叠加", "同时", "一起", "一块", "一并", "抵扣", "还能用", "和"))
            # 涉及叠加或跨两条强相关规则的复合咨询（如信用卡+积分、618满减+会员券）时，联合返回第二条高置信依据。
            if len(scored) > 1:
                second_score, second_lex, second_citation = scored[1]
                same_promo_domain = (
                    top_domain == "promotion_and_member_policy"
                    and (second_citation.metadata or {}).get("knowledge_domain") == top_domain
                )
                if (same_promo_domain and ((asks_stacking and second_score >= MIN_EVIDENCE_SCORE) or second_lex >= 0.36)) or (
                    second_lex >= 0.38 and second_score >= 0.42
                ):
                    selected.append(second_citation)
        cached_version = index.version
        RAG_RETRIEVAL_CACHE[retrieval_cache_key] = (selected, cached_version)

    if not selected:
        looks_like_policy_query = any(cue in cleaned for cue in POLICY_QUESTION_CUES)
        return PublicKnowledgeResult(
            matched=False,
            low_confidence=looks_like_policy_query,
            citations=[],
            answer=(
                "暂未在小哲电商公司已发布的知识库中检索到与该问题充分匹配的规则依据，建议以订单或活动页面说明为准，或联系人工客服核实。"
                if looks_like_policy_query
                else ""
            ),
            index_version=index.version,
            retrieval_cache_hit=retrieval_cache_hit,
        )

    policy_ids = tuple(str((c.metadata or {})["policy_id"]) for c in selected)
    cacheable = all((c.metadata or {}).get("cache_scope") == "public_shared" for c in selected)
    grounded_answer = " ".join(c.snippet for c in selected)
    return PublicKnowledgeResult(
        matched=True,
        low_confidence=False,
        citations=list(selected),
        answer=grounded_answer,
        index_version=index.version,
        cacheable=cacheable,
        policy_ids=policy_ids,
        retrieval_cache_hit=retrieval_cache_hit,
    )


REFUND_POLICY = load_knowledge_citation("after_sale_policy.md")
RETURN_POLICY = load_knowledge_citation("received_return_policy.md")
INVOICE_FAQ = load_knowledge_citation("payment_invoice_policy.md")
