"""从已发布的知识 Markdown 文件检索证据，并在精排或本地降级校准后输出可引用 Citation。"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from typing import Any

import httpx
from api.schemas import *
from course_runtime.course_logging import LOGGER_NAME, log_course_event
from openai import APIError as OpenAIAPIError
from pymilvus.exceptions import MilvusException
from rag.hybrid_retrieval import normalize_query, retrieve_knowledge
from safety.source_guard import inspect_source
from state.session_state import COMMON_HIT_CACHE

FAQ_MIN_EVIDENCE_SCORE = 0.34
logger = logging.getLogger(LOGGER_NAME)
_RAG_BACKEND_ERRORS = (
    MilvusException,
    OpenAIAPIError,
    httpx.HTTPError,
    httpx.InvalidURL,
    TimeoutError,
    RuntimeError,
    OSError,
    ValueError,
)


@dataclass(frozen=True)
class KnowledgePathResult:
    """稳定知识路径的确定性结果，供 Agent 编排层直接拼装响应。"""

    answer: str
    citations: list[Citation]
    risk_level: RiskLevel
    next_action: NextAction
    needs_human_approval: bool
    cache_hit: bool = False
    cache_key: str | None = None
    rerank: dict[str, Any] | None = None
    retrieval_debug: dict[str, Any] | None = None
    trace_events: tuple[tuple[str, dict[str, Any]], ...] = ()


def low_confidence_result(session_id: str, intent: Intent) -> KnowledgePathResult:
    """纯知识低置信场景保守兜底，不让模型编造隐藏规则。"""
    answer = (
        "没有检索到小哲电商公司已发布且与当前问题充分匹配的可信 FAQ，我不能用相似但无关的知识代替答案。建议补充具体问题，或转人工客服进一步核实。"
        if intent == "faq_query"
        else "没有检索到小哲电商公司已发布的可信活动或会员规则，我不能编造隐藏券规则。建议以活动页和结算页展示为准，或转人工客服进一步核实。"
    )
    log_course_event(
        "RAG_LOW_CONFIDENCE",
        "可信证据不足，RAG 已停止生成并转入保守兜底",
        teaching=True,
        intent=intent,
        evidence_count=0,
        next_action="transfer_to_human",
    )
    return KnowledgePathResult(
        answer=answer,
        citations=[],
        risk_level="medium",
        next_action="transfer_to_human",
        needs_human_approval=False,
        trace_events=(
            (
                "rag_low_confidence_fallback",
                {
                    "session_id": session_id,
                    "intent": intent,
                    "hit_count": 0,
                    "retrieval_stage": "pre_retrieval",
                    "pending_action": "transfer_to_human",
                    "status": "low_confidence",
                },
            ),
        ),
    )


def _rag_backend_degraded_result(
    session_id: str, intent: Intent, exc: Exception
) -> KnowledgePathResult:
    """Milvus 或 Embedding 运行时不可达时显式告警并降级转人工，避免向用户直接抛出 HTTP 500。"""
    logger.warning(
        f"知识检索基础设施异常（{type(exc).__name__}），已降级转人工核实",
        extra={"event_code": "RAG_BACKEND_DEGRADED"},
    )
    fallback = low_confidence_result(session_id, intent)
    return KnowledgePathResult(
        answer=fallback.answer,
        citations=[],
        risk_level=fallback.risk_level,
        next_action=fallback.next_action,
        needs_human_approval=fallback.needs_human_approval,
        retrieval_debug={
            "mode": "rag_backend_degraded",
            "rerank_mode": "degraded_unavailable",
            "rerank_degraded": False,
            "degraded": True,
            "degradation_reason": "rag_backend_unavailable",
            "error_type": type(exc).__name__,
        },
        trace_events=(
            (
                "degradation_triggered",
                {
                    "session_id": session_id,
                    "intent": intent,
                    "reason": "rag_backend_unavailable",
                    "error_type": type(exc).__name__,
                    "fallback_action": "transfer_to_human",
                },
            ),
            *fallback.trace_events,
        ),
    )


def faq_knowledge_result(session_id: str, user_message: str) -> KnowledgePathResult:
    """按真实问题选择 FAQ 证据；公共缓存只保存通过证据门的知识答案。"""
    try:
        retrieval = retrieve_knowledge(user_message, "faq_query")
    except _RAG_BACKEND_ERRORS as exc:
        return _rag_backend_degraded_result(session_id, "faq_query", exc)
    citation = next(
        (
            item
            for item in retrieval.citations
            if (item.metadata or {}).get("knowledge_domain") == "faq"
            and item.score >= FAQ_MIN_EVIDENCE_SCORE
        ),
        None,
    )
    if citation is None:
        log_course_event(
            "RAG_EVIDENCE_GATE",
            "FAQ 候选未通过最低证据分数门",
            teaching=True,
            accepted=False,
            threshold=FAQ_MIN_EVIDENCE_SCORE,
            candidates=[
                {"policy_id": (item.metadata or {}).get("policy_id"), "score": item.score}
                for item in retrieval.citations
            ],
        )
        fallback = low_confidence_result(session_id, "faq_query")
        return KnowledgePathResult(
            answer=fallback.answer,
            citations=[],
            risk_level=fallback.risk_level,
            next_action=fallback.next_action,
            needs_human_approval=fallback.needs_human_approval,
            retrieval_debug={
                **retrieval.debug,
                "faq_selection": {
                    "accepted": False,
                    "reason": "no_candidate_passed_evidence_gate",
                    "threshold": FAQ_MIN_EVIDENCE_SCORE,
                    "selected_policy_id": None,
                },
            },
            trace_events=fallback.trace_events,
        )

    metadata = citation.metadata or {}
    policy_id = str(metadata["policy_id"])
    index_version = str(retrieval.debug["index_version"])
    cacheable = metadata.get("cache_scope") == "public_shared"
    cache_key = f"faq:{index_version}:{policy_id}" if cacheable else None
    source_report = inspect_source("rag_document", citation.snippet)
    if source_report["tainted"]:
        log_course_event(
            "RAG_SOURCE_GUARD",
            "候选知识包含不可信指令，已在进入 Prompt 前拒绝",
            teaching=True,
            policy_id=policy_id,
            source=citation.source,
            guard_reason=source_report.get("reason"),
        )
        fallback = low_confidence_result(session_id, "faq_query")
        return KnowledgePathResult(
            answer=fallback.answer,
            citations=[],
            risk_level=fallback.risk_level,
            next_action=fallback.next_action,
            needs_human_approval=fallback.needs_human_approval,
            retrieval_debug={
                **retrieval.debug,
                "faq_selection": {
                    "accepted": False,
                    "reason": "tainted_knowledge_rejected",
                    "threshold": FAQ_MIN_EVIDENCE_SCORE,
                    "selected_policy_id": policy_id,
                },
            },
            trace_events=fallback.trace_events,
        )
    selection_debug = {
        **retrieval.debug,
        "faq_selection": {
            "accepted": True,
            "reason": "top_ranked_candidate_passed_evidence_gate",
            "threshold": FAQ_MIN_EVIDENCE_SCORE,
            "selected_policy_id": policy_id,
            "selected_score": citation.score,
            "knowledge_version": metadata.get("knowledge_version"),
            "cache_key": cache_key,
        },
    }
    log_course_event(
        "RAG_EVIDENCE_GATE",
        "FAQ 头部候选已通过证据门",
        teaching=True,
        accepted=True,
        threshold=FAQ_MIN_EVIDENCE_SCORE,
        selected_policy_id=policy_id,
        selected_score=citation.score,
        knowledge_version=metadata.get("knowledge_version"),
    )
    cached = COMMON_HIT_CACHE.get(cache_key) if cache_key else None
    if cached:
        log_course_event(
            "RAG_ANSWER_CACHE_HIT",
            "已命中经过证据校验的公共知识答案缓存",
            teaching=True,
            cache_key=cache_key,
            policy_id=policy_id,
            cache_scope=metadata.get("cache_scope") or "public_shared",
        )
        return KnowledgePathResult(
            answer=str(cached["answer"]),
            citations=[Citation.model_validate(cached["citation"])],
            risk_level="low",
            next_action="answer_user",
            needs_human_approval=False,
            cache_hit=True,
            cache_key=cache_key,
            retrieval_debug=selection_debug,
        )

    answer = citation.snippet.strip()
    # policy_id 与索引版本共同确定公共知识；模型话术和 Runtime Context 永不进入缓存。
    if cache_key:
        COMMON_HIT_CACHE[cache_key] = {
            "answer": answer,
            "citation": citation.model_dump(),
            "policy_id": policy_id,
            "knowledge_version": str(metadata.get("knowledge_version") or index_version),
            "query_fingerprint": hashlib.sha256(normalize_query(user_message).encode("utf-8")).hexdigest()[:12],
            "source": "verified_knowledge_answer",
            "scope": str(metadata.get("cache_scope") or "public_shared"),
        }
        log_course_event(
            "RAG_ANSWER_CACHE_WRITE",
            "可信知识答案已写入公共缓存，Runtime Context 不进入缓存",
            teaching=True,
            cache_key=cache_key,
            policy_id=policy_id,
            knowledge_version=metadata.get("knowledge_version"),
            cache_scope=metadata.get("cache_scope") or "public_shared",
        )
    return KnowledgePathResult(
        answer=answer,
        citations=[citation],
        risk_level="low",
        next_action="answer_user",
        needs_human_approval=False,
        cache_key=cache_key,
        retrieval_debug=selection_debug,
        trace_events=(
            (
                "rag_pre_retrieved",
                {
                    "session_id": session_id,
                    "hit_count": 1,
                    "retrieval_stage": "pre_retrieval",
                    "policy_id": policy_id,
                    "score": citation.score,
                    "knowledge_version": metadata.get("knowledge_version"),
                    "rerank_mode": retrieval.debug.get("rerank_mode"),
                    "rerank_degraded": bool(retrieval.debug.get("rerank_degraded")),
                },
            ),
        ),
    )


def promotion_policy_result(session_id: str, user_message: str) -> KnowledgePathResult:
    """活动和会员券问题先走双路召回与商业精排（异常时退回本地校准），再由证据门决定最终引用。"""
    normalized = user_message.replace(" ", "").lower()
    if any(term in normalized for term in ("隐藏券", "火星会员", "不存在的活动", "未知活动", "未发布")):
        candidates: list[tuple[Citation, float, list[str]]] = []
        retrieval_debug = {"mode": "evidence_gate_blocked_before_retrieval", "reason": "unsupported_policy_claim"}
        log_course_event(
            "RAG_EVIDENCE_GATE",
            "问题要求未发布规则，证据门已在检索前阻断",
            teaching=True,
            accepted=False,
            reason="unsupported_policy_claim",
        )
    else:
        try:
            retrieval = retrieve_knowledge(user_message, "promotion_query")
        except _RAG_BACKEND_ERRORS as exc:
            return _rag_backend_degraded_result(session_id, "promotion_query", exc)
        retrieval_debug = retrieval.debug
        allowed_policy_ids = _promotion_scope_policy_ids(normalized)
        source_scores = retrieval.debug.get("source_scores", {})
        candidates = [
            (
                citation,
                citation.score,
                list(
                    source_scores
                    .get((citation.metadata or {}).get("policy_id"), {})
                    .get("sources", [])
                ),
            )
            for citation in retrieval.citations
            if (citation.metadata or {}).get("policy_id") in allowed_policy_ids
            and not source_scores.get((citation.metadata or {}).get("policy_id"), {}).get(
                "semantic_gate_blocked", False
            )
        ]
        log_course_event(
            "RAG_SCOPE_FILTERED",
            "召回候选已按当前活动问题的规则范围过滤",
            teaching=True,
            allowed_policy_ids=sorted(allowed_policy_ids),
            candidates=[
                {"policy_id": (citation.metadata or {}).get("policy_id"), "score": score, "recall_sources": reasons}
                for citation, score, reasons in candidates
            ],
        )
    mode = retrieval_debug.get("rerank_mode", "lesson41_lightweight")
    if mode == "commercial_reranker":
        reranked = candidates
    else:
        reranked = _rerank_promotion_candidates(user_message, candidates)
    reranked = [item for item in reranked if item[1] >= FAQ_MIN_EVIDENCE_SCORE]
    if "叠加" in normalized and len(reranked) < 2:
        reranked = []
    citations = [citation for citation, _score, _reasons in reranked]
    if not citations:
        result = low_confidence_result(session_id, "promotion_query")
        return KnowledgePathResult(
            answer=result.answer,
            citations=result.citations,
            risk_level=result.risk_level,
            next_action=result.next_action,
            needs_human_approval=result.needs_human_approval,
            retrieval_debug=retrieval_debug,
            trace_events=(
                (
                    "rag_evidence_gate_blocked",
                    {
                        "session_id": session_id,
                        "intent": "promotion_query",
                        "hit_count": 0,
                        "retrieval_stage": "pre_retrieval",
                        "status": "low_confidence",
                        "reason": "no_trusted_policy_citation",
                    },
                ),
                *result.trace_events,
            ),
        )
    rerank_debug = _build_rerank_debug(reranked, mode)
    rerank_debug["retrieval"] = retrieval_debug
    log_course_event(
        "RAG_RERANKED",
        "候选已按当前问题的业务约束重新排序，引用顺序随之确定",
        teaching=True,
        mode=rerank_debug["mode"],
        policy_ids=rerank_debug["policy_ids"],
        scores=rerank_debug["scores"],
        reasons=rerank_debug["reasons"],
    )
    return KnowledgePathResult(
        answer=" ".join(citation.snippet for citation in citations),
        citations=citations,
        risk_level="low",
        next_action="answer_user",
        needs_human_approval=False,
        rerank=rerank_debug,
        retrieval_debug=retrieval_debug,
        trace_events=(
            (
                "rag_pre_retrieved",
                {
                    "session_id": session_id,
                    "hit_count": len(citations),
                    "retrieval_stage": "pre_retrieval",
                    "policy_id": "promotion_618_stack_rule",
                    "candidate_policy_ids": [
                        citation.metadata.get("policy_id") for citation, _score, _reasons in candidates if citation.metadata
                    ],
                },
            ),
            (
                "rag_reranked",
                {
                    "session_id": session_id,
                    "mode": rerank_debug["mode"],
                    "rerank_degraded": bool(retrieval_debug.get("rerank_degraded")),
                    "reranked_policy_ids": rerank_debug["policy_ids"],
                    "top_policy_id": rerank_debug["policy_ids"][0] if rerank_debug["policy_ids"] else None,
                    "rerank_reasons": rerank_debug["reasons"],
                },
            ),
        ),
    )


def _promotion_scope_policy_ids(normalized_query: str) -> set[str]:
    """单一问题只引用对应规则；明确问叠加时才联合两类证据。"""
    asks_promotion = any(term in normalized_query for term in ("618", "大促", "活动", "满减", "300减40"))
    asks_member = any(term in normalized_query for term in ("会员", "会员券", "金卡", "优惠券"))
    if asks_promotion and not asks_member:
        return {"promotion_618_stack_rule"}
    if asks_member and not asks_promotion:
        return {"member_coupon_gold_rule"}
    return {"promotion_618_stack_rule", "member_coupon_gold_rule"}


def _rerank_promotion_candidates(
    user_message: str,
    candidates: list[tuple[Citation, float, list[str]]],
) -> list[tuple[Citation, float, list[str]]]:
    """离线或商用模型不可用时，根据问题的业务约束重排。"""
    normalized = user_message.replace(" ", "").lower()
    reranked: list[tuple[Citation, float, list[str]]] = []
    for citation, score, reasons in candidates:
        policy_id = citation.metadata.get("policy_id") if citation.metadata else ""
        final_score = score
        final_reasons = list(reasons)
        if policy_id == "promotion_618_stack_rule" and any(term in normalized for term in ("618", "满减", "300减40", "大促")):
            final_score += 0.18
            final_reasons.append("当前大促规则加权")
        if policy_id == "member_coupon_gold_rule" and any(term in normalized for term in ("金卡", "会员券")):
            final_score += 0.16
            final_reasons.append("会员券条件匹配")
        if "叠加" in normalized:
            final_score += 0.08
            final_reasons.append("叠加问题需要联合引用")
        reranked.append((citation, round(min(1.0, final_score), 3), final_reasons))
    return sorted(reranked, key=lambda item: item[1], reverse=True)


def _build_rerank_debug(reranked: list[tuple[Citation, float, list[str]]], mode: str) -> dict[str, Any]:
    """把 rerank 结果压成公开调试状态，方便第 41 课观察最终闭环。"""
    policy_ids = [citation.metadata.get("policy_id") for citation, _score, _reasons in reranked if citation.metadata]
    return {
        "mode": mode,
        "policy_ids": policy_ids,
        "scores": {citation.metadata.get("policy_id"): score for citation, score, _reasons in reranked if citation.metadata},
        "reasons": {citation.metadata.get("policy_id"): reasons for citation, _score, reasons in reranked if citation.metadata},
    }
