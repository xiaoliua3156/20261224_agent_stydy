"""第 16a 课索引更新与 RAG 缓存版 Agent。"""

from __future__ import annotations

from course_runtime.course_logging import log_course_event, observe_chat

from api.schemas import ChatRequest, ChatResponse
from models.llm_client import StableRagAnswerResult, generate_stable_rag_answer
from rag.hybrid_retrieval import retrieve_knowledge
from rag.planning import classify_intent, pre_retrieval_plan
from rag.prompting import build_citations, render_rag_messages


class Lesson16aAgent:
    """索引更新与 RAG 缓存版 Agent。"""

    def __init__(self) -> None:
        """初始化最小会话状态。"""

        self._message_count_by_session: dict[str, int] = {}

    @observe_chat
    def chat(self, request: ChatRequest) -> ChatResponse:
        """执行一次带索引版本和检索缓存的 Hybrid RAG 问答。"""

        self._message_count_by_session[request.session_id] = (
            self._message_count_by_session.get(request.session_id, 0) + 1
        )
        message_count = self._message_count_by_session[request.session_id]
        intent = classify_intent(request.user_message)
        log_course_event("INTENT_CLASSIFIED", "意图识别完成", intent=intent)
        plan = pre_retrieval_plan(request, intent)
        log_course_event(
            "RETRIEVAL_PLAN_CREATED",
            "检索计划生成完成",
            teaching=True,
            scene=plan.scene,
            rewritten_query=plan.rewritten_query,
            allowed_topics=plan.allowed_topics,
            keyword_terms=plan.keyword_terms,
        )
        reliable_hits, retrieval_debug = retrieve_knowledge(plan)
        realtime_gap = retrieval_debug["realtime_gap"]
        if not realtime_gap:
            log_course_event(
                "HYBRID_RETRIEVED",
                "双路检索结果已就绪",
                vector_chunk_ids=retrieval_debug["vector_chunk_ids"],
                keyword_chunk_ids=retrieval_debug["keyword_chunk_ids"],
            )
        log_course_event(
            "RAG_CACHE_DECISION",
            "稳定知识检索缓存判断完成",
            teaching=True,
            **retrieval_debug["cache"],
        )
        citations = build_citations(reliable_hits)
        log_course_event("CITATIONS_BUILT", "可靠引用生成完成", citation_count=len(citations))
        if reliable_hits:
            model_answer = generate_stable_rag_answer(
                render_rag_messages(
                    request, plan, reliable_hits, retrieval_debug["index"]["version"]
                )
            )
        else:
            if realtime_gap:
                answer = "我目前只能回答一般规则。要确认这笔业务的实际进度或当前库存，需要通过业务系统查询。"
                reason = "realtime_gap_no_model_answer"
            else:
                answer = "我现在没有找到足够可靠的小哲电商规则依据，不能直接给出结论。请补充商品、活动页或售后条件后再核验。"
                reason = "low_confidence_no_model_answer"
            model_answer = StableRagAnswerResult(
                answer=answer,
                used_model=False,
                fallback_reason=reason,
                source="stable_rag_guardrail",
            )

        reasoning_summary = (
            ["当前问题需要查询实时业务事实，本轮跳过知识检索。"]
            if realtime_gap
            else [
                f"本轮索引版本是 {retrieval_debug['index']['version']}，检索缓存命中为 {retrieval_debug['cache']['cache_hit']}。"
            ]
        )
        session_state = {
            "agent_version": "lesson-16a-milvus-hybrid-rag",
            "message_count": message_count,
            "runtime_context": {
                "user_id": request.runtime_user_id,
                "nickname": request.runtime_nickname,
                "member_level": request.runtime_member_level,
                "risk_level": request.runtime_risk_level,
                "page_context": request.runtime_context or {},
            },
            "rag": {
                "mode": "hybrid_rag_with_index_cache",
                "plan": plan.model_dump(),
                "matched_chunk_ids": [hit.chunk.chunk_id for hit in reliable_hits],
                "confidence_level": "high" if reliable_hits else "low",
                "citation_count": len(citations),
                "model_answer": model_answer.model_dump(),
                **retrieval_debug,
            },
            "next_gap": "知识库检索越来越稳，但用户开始问订单、物流、库存和退款进度。知识库再强，也查不到正在路上的快递，下一幕必须让 Agent 使用业务工具。",
        }
        return ChatResponse(
            session_id=request.session_id,
            answer=model_answer.answer,
            intent=intent,
            citations=citations,
            reasoning_summary=reasoning_summary,
            session_state=session_state,
        )
