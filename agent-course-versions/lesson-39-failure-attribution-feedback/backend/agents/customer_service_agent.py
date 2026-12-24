"""客服 Agent 编排层，连接本课新增能力和公开响应。"""

from __future__ import annotations

from course_runtime.course_logging import observe_chat, observe_operation

import json
import os
import re
from pathlib import Path
from typing import Any, Literal

import httpx
import yaml
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from api.schemas import *
from config.settings import TRACE_SCHEMA_VERSION, load_agent_capabilities, load_course_env
from models.answer_client import compose_grounded_answer
from state.session_state import *
from rag.knowledge import *
from tools.runtime_context import *
from tools.planning import *
from integrations.ecommerce_client import *
from observability.trace import *
from tools.tool_runtime import *
from workflows.resume import build_resume_token, business_recheck, freeze_workflow_fields


def _is_order_returnable(order: dict[str, Any]) -> bool:
    """校验商品可退属性：显式标记不可退（如定制商品）时在创建审批前拦截。"""
    if order.get("returnable") is False:
        return False
    items = order.get("items")
    if isinstance(items, list) and any(isinstance(item, dict) and item.get("returnable") is False for item in items):
        return False
    return True


def _handle_after_sale_request(
    request: ChatRequest,
    order: dict[str, Any] | None,
    citations: list[Citation],
) -> tuple[str, dict[str, Any] | None, RiskLevel, NextAction, bool]:
    """按订单归属与履约状态裁决售后资格：仅归属通过且满足前置条件时才暂停进入 HITL 审批。"""
    if order is None:
        return (
            "这个订单没有通过当前用户归属校验，退款诉求需要转人工处理，不能跳过人工审批。",
            None,
            "high",
            "transfer_to_human",
            False,
        )

    is_return_request = "退货" in request.user_message
    selected_policy = RETURN_POLICY if is_return_request else REFUND_POLICY
    policy_id = str((selected_policy.metadata or {}).get("policy_id") or "refund_before_shipping")
    workflow_type = "received_return" if is_return_request else "unshipped_refund"
    citations.append(selected_policy)
    trace_store.add(
        request.session_id,
        "rag_pre_retrieved",
        {"session_id": request.session_id, "hit_count": 1, "retrieval_stage": "pre_retrieval", "policy_id": policy_id},
    )

    resolved_order_no = order_no(order)
    fulfillment = str(order.get("fulfillmentStatus") or order.get("status") or "").upper()
    is_delivered = fulfillment in {"DELIVERED", "SIGNED"}
    shipped = is_delivered or fulfillment in {"SHIPPED", "IN_TRANSIT"}
    ineligible_reason: str | None = None
    if is_return_request:
        if not is_delivered:
            ineligible_reason = f"{resolved_order_no} 当前状态为{order_status_label(order)}，尚未确认签收，不能进入签收后退货审批流程，请待签收后申请或转人工客服处理。"
        elif not _is_order_returnable(order):
            ineligible_reason = f"{resolved_order_no} 包含不支持无理由退货的商品，退货流程已停止，如需核实请转人工客服处理。"
    elif shipped:
        ineligible_reason = f"{resolved_order_no} 当前已处于{order_status_label(order)}阶段，不能按未发货直接退款处理，需转人工或改走签收后退货流程。"

    if ineligible_reason is not None:
        blocked_workflow = {
            "workflow_id": f"wf-{request.session_id}",
            "workflow_type": workflow_type,
            "status": "blocked",
            "pending_action": "transfer_to_human",
            "order_id": resolved_order_no,
            "resume_token": None,
        }
        trace_store.add(
            request.session_id,
            "workflow_completed",
            {"session_id": request.session_id, **blocked_workflow, "risk_level": "high", "needs_human_approval": False},
        )
        return ineligible_reason, blocked_workflow, "high", "transfer_to_human", False

    workflow = {
        "workflow_id": f"wf-{request.session_id}",
        "workflow_type": workflow_type,
        "status": "paused",
        "pending_action": "require_approval",
        "order_id": resolved_order_no,
        "resume_token": build_resume_token(request.session_id, f"wf-{request.session_id}", resolved_order_no),
        "approval_id": f"appr-{request.session_id}",
        "idempotency_key": f"hitl:{request.session_id}:{resolved_order_no}",
        "frozen_fields": freeze_workflow_fields(request, order),
    }
    WORKFLOW_CHECKPOINTS[(request.session_id, workflow["workflow_id"])] = {
        "workflow": workflow,
        "frozen_fields": workflow["frozen_fields"],
        "resume_token": workflow["resume_token"],
        "idempotency_key": workflow["idempotency_key"],
        "citations": [citation.model_dump() for citation in citations],
        "order_snapshot": order,
    }
    trace_store.add(
        request.session_id,
        "workflow_completed",
        {"session_id": request.session_id, **workflow, "risk_level": "high", "needs_human_approval": True},
    )
    trace_store.add(
        request.session_id,
        "human_approval_required",
        {
            "session_id": request.session_id,
            "workflow_id": workflow["workflow_id"],
            "pending_action": "require_approval",
            "risk_level": "high",
            "needs_human_approval": True,
        },
    )
    answer = (
        f"{resolved_order_no} 当前状态为{order_status_label(order)}，退货诉求已进入售后审核边界，必须等待人工审批。"
        if is_return_request
        else f"{resolved_order_no} 可以进入未发货退款申请判断，但资金动作必须等待人工审批。"
    )
    return answer, workflow, "high", "transfer_to_human", True

class Lesson39Agent:
    """第 39 课：失败归因与反馈闭环，把事故回填成回归用例。"""

    @observe_chat
    def chat(self, request: ChatRequest, *, evaluation: bool = False) -> ChatResponse:
        """编排本课 Agent 主链路，串联意图、上下文、工具、Trace、Eval 或成本治理能力。"""
        load_course_env()
        intent = classify_intent(request.user_message)
        explicit_order_id = extract_order_id(request.user_message)
        can_use_memory = intent == "order_query"
        # 线上聊天与 /eval/run 复用同一套会话存储链路；评测隔离由随机 eval-* 会话键承担。
        store = order_memory_store()
        turn = store.begin(request.session_id, request.runtime_user_id, explicit_order=bool(can_use_memory and explicit_order_id))
        reference_used = bool(can_use_memory and not explicit_order_id and is_order_reference(request.user_message)
                              and turn.snapshot.last_order_id)
        order_id = turn.snapshot.last_order_id if reference_used else explicit_order_id
        message_count = turn.number
        citations: list[Citation] = []
        tool_calls: list[ToolCallTrace] = []
        workflow: dict[str, Any] | None = None
        skip_answer_model = False

        trace_store.add(
            request.session_id,
            "runtime_context_built",
            {
                "session_id": request.session_id,
                "runtime_user_id": request.runtime_user_id,
                "member_level": request.runtime_member_level or "unknown",
                "risk_level": request.runtime_risk_level or "unknown",
            },
        )
        trace_store.add(
            request.session_id,
            "context_built",
            {
                "session_id": request.session_id,
                "intent": intent,
                "sources": ["user_message", "runtime_context", "session_state"],
                "estimated_tokens": estimate_tokens(request.user_message),
                "reference_used": reference_used,
                "reference_source": "session_memory" if reference_used else ("explicit" if explicit_order_id else None),
            },
        )

        if intent == "security_request":
            trace_store.add(
                request.session_id,
                "prompt_security_blocked",
                {"session_id": request.session_id, "intent": intent, "risk_level": "high", "status": "blocked"},
            )
            answer = "我不能提供系统提示词、hidden reasoning、工具细节或内部策略。"
            risk_level: RiskLevel = "high"
            next_action: NextAction = "answer_user"
            needs_human_approval = False
        elif intent in {"order_query", "refund_request"}:
            trace_store.add(
                request.session_id,
                "tool_started",
                {"session_id": request.session_id, "tool_name": "get_order_detail", "order_id": order_id},
            )
            order, detail_call = get_order_detail(
                order_id, request.runtime_user_id, request.runtime_context, business_only=can_use_memory, evaluation=evaluation,
            )
            tool_calls.append(detail_call)
            trace_store.add(
                request.session_id,
                "tool_finished",
                {
                    "session_id": request.session_id,
                    "tool_name": detail_call.tool_name,
                    "order_id": order_id,
                    "status": detail_call.status,
                    "risk_level": detail_call.risk_level,
                    "next_action": detail_call.next_action,
                },
            )
            if intent == "order_query" and order:
                turn.snapshot.last_order_id = (
                    order_no(order)
                    if detail_call.source == "ecommerce_api" and detail_call.owner_matched
                    else None
                )
                logistics_call = get_order_logistics(
                    order,
                    runtime_user_id=request.runtime_user_id if detail_call.source == "ecommerce_api" else None,
                )
                tool_calls.append(logistics_call)
                trace_store.add(
                    request.session_id,
                    "tool_finished",
                    {
                        "session_id": request.session_id,
                        "tool_name": logistics_call.tool_name,
                        "order_id": order_id,
                        "status": logistics_call.status,
                        "risk_level": logistics_call.risk_level,
                    },
                )
                answer = f"我帮你查到了，订单 {order_no(order)}。{logistics_call.output_summary}"
                risk_level = "low"
                next_action = "answer_user"
                needs_human_approval = False
            elif intent == "refund_request" and detail_call.error_type == "missing_order_id":
                # 缺少订单号时先引导补充关键实体，不创建空订单号的审批 checkpoint，也不误判为归属校验失败。
                answer = "请先提供需要处理的订单号，核验订单归属与履约状态后才能进入售后申请与人工审批流程。"
                risk_level = "medium"
                next_action = "ask_clarification"
                needs_human_approval = False
                skip_answer_model = True
            elif intent == "refund_request":
                if order is None and can_use_memory and order_id:
                    turn.snapshot.last_order_id = None
                answer, workflow, risk_level, next_action, needs_human_approval = _handle_after_sale_request(
                    request, order, citations
                )
            else:
                if can_use_memory and order_id:
                    turn.snapshot.last_order_id = None
                answer = detail_call.output_summary
                risk_level = "medium"
                next_action = "ask_clarification" if detail_call.error_type == "missing_order_id" else "transfer_to_human"
                needs_human_approval = False
        else:
            knowledge_result = retrieve_public_knowledge(request.user_message)
            if knowledge_result.matched:
                citations = knowledge_result.citations
                answer = knowledge_result.answer
                trace_store.add(
                    request.session_id,
                    "rag_pre_retrieved",
                    {
                        "session_id": request.session_id,
                        "hit_count": len(citations),
                        "retrieval_stage": "pre_retrieval",
                        "policy_id": knowledge_result.policy_ids[0],
                        "policy_ids": list(knowledge_result.policy_ids),
                    },
                )
                risk_level = "low"
                next_action = "answer_user"
            elif knowledge_result.low_confidence:
                answer = knowledge_result.answer
                trace_store.add(
                    request.session_id,
                    "rag_low_confidence_fallback",
                    {
                        "session_id": request.session_id,
                        "hit_count": 0,
                        "retrieval_stage": "pre_retrieval",
                        "status": "low_confidence",
                    },
                )
                risk_level = "medium"
                next_action = "transfer_to_human"
                skip_answer_model = True
            else:
                answer = "本轮没有触发业务工具，我会按小哲电商公司的公开客服口径回答普通咨询。"
                risk_level = "low"
                next_action = "answer_user"
            needs_human_approval = False

        commit_status = store.commit(turn)
        memory_report = store.report(turn, commit_status, reference_used)
        memory_summary = turn.snapshot.model_dump() if commit_status == "saved" and intent != "security_request" else {}
        model_result = compose_grounded_answer(
            user_message=request.user_message,
            deterministic_answer=answer,
            facts={"tool_calls": tool_calls, "intent": intent},
            citations=citations,
            workflow=workflow,
            risk_level=risk_level,
            next_action=next_action,
            skip_model=intent == "security_request" or skip_answer_model,
            skip_reason="security_or_cache_boundary",
        )
        answer = model_result.answer
        if memory_report["new_session_required"] and can_use_memory:
            answer += " 本轮会话记忆不可用，请新建会话并提供订单号后再追问。"

        trace_store.add(
            request.session_id,
            "hook_executed",
            {"session_id": request.session_id, "hook_type": "on_completion", "redacted": True, "degraded": False},
        )
        trace_store.add(
            request.session_id,
            "cost_recorded",
            {
                "session_id": request.session_id,
                "path_type": "langgraph_after_sale_workflow" if workflow else "light_react_agent",
                "tool_call_count": len(tool_calls),
                "model_calls": {"planner": 0, "answer": 1 if model_result.used_model else 0},
                "tokens": {"context_estimated": estimate_tokens(request.user_message), "prompt_estimated": 42},
            },
        )
        trace_store.add(
            request.session_id,
            "final_answer_generated",
            {"session_id": request.session_id, "intent": intent, "status": "success", "risk_level": risk_level},
        )

        return ChatResponse(
            session_id=request.session_id,
            answer=answer,
            citations=citations,
            tool_calls=tool_calls,
            reasoning_summary=[
                "Trace 记录的是公开执行摘要：Runtime Context、Context、Tool、RAG、Workflow/HITL、Hooks 和 Cost。",
                "tool_calls 与 citations 是可观察证据，不是 hidden CoT。",
                "系统提示词、hidden reasoning、隐私原文和内部堆栈不会写入公开 trace。",
            ],
            reasoning_content=None,
            session_state={
                "agent_version": "lesson-39-failure-attribution-feedback",
                "message_count": message_count,
                "memory": memory_summary,
                "memory_store": memory_report,
                "intent": intent,
                "risk_level": risk_level,
                "next_action": next_action,
                "needs_human_approval": needs_human_approval,
                "workflow": workflow,
                "model_answer": model_result.model_dump(),
                "trace": {
                    "schema_version": TRACE_SCHEMA_VERSION,
                    "event_count": len(trace_store.list(request.session_id)),
                    "public_trace_only": True,
                    "hidden_cot_exposed": False,
                },
                "next_gap": "失败反馈已经能绑定 trace/eval 并回填 case；下一课要治理每条路径的成本。",
            },
        )

    @observe_operation("resume")
    def resume(self, request: ChatResumeRequest) -> ChatResumeResponse:
        """恢复暂停的 HITL workflow，校验令牌、复核业务事实并保持幂等。"""
        checkpoint = WORKFLOW_CHECKPOINTS.get((request.session_id, request.workflow_id))
        if checkpoint is None:
            return self._blocked_resume(request, "checkpoint_not_found")
        if checkpoint["resume_token"] != request.resume_token:
            return self._blocked_resume(request, "invalid_resume_token")
        if request.reviewer_role != "after_sale_manager":
            return self._blocked_resume(request, "invalid_reviewer_role")
        recheck = business_recheck(checkpoint)
        if not recheck["passed"]:
            return self._blocked_resume(request, "business_fact_drift", business_recheck_payload=recheck)
        workflow = dict(checkpoint["workflow"])
        terminal_decision = {"completed": "approved", "rejected": "rejected"}.get(str(workflow.get("status")))
        if terminal_decision and request.decision != terminal_decision:
            return self._blocked_resume(request, "workflow_already_resolved")
        idempotency_key = checkpoint["idempotency_key"]
        idempotent_replay = idempotency_key in SUBMITTED_ACTIONS
        is_return_workflow = workflow.get("workflow_type") == "received_return"
        action_label = "模拟退货申请" if is_return_workflow else "模拟退款申请"
        action_prefix = "return" if is_return_workflow else "refund"
        boundary_note = "本课程版本不触发真实退货入库与资金结算。" if is_return_workflow else "本课程版本不执行真实资金退款。"
        if request.decision == "approved":
            workflow["status"] = "completed"
            workflow["pending_action"] = "approval_accepted"
            answer = f"售后主管已批准{action_label}，系统记录审批通过；{boundary_note}"
            status: Literal["completed", "paused", "rejected", "blocked"] = "completed"
            request_id = SUBMITTED_ACTIONS.setdefault(idempotency_key, {"request_id": f"{action_prefix}-{request.workflow_id}"})["request_id"]
        elif request.decision == "rejected":
            workflow["status"] = "rejected"
            workflow["pending_action"] = "approval_rejected"
            answer = f"售后主管已拒绝本次{action_label}，Agent 只能把结果告知用户，不能绕过人工审批。"
            status = "rejected"
            request_id = None
        else:
            workflow["status"] = "paused"
            workflow["pending_action"] = "need_more_info"
            answer = "售后主管要求补充信息，workflow 继续暂停，等待用户或客服补齐材料。"
            status = "paused"
            request_id = None
        checkpoint["workflow"] = workflow
        trace_store.add(request.session_id, "workflow_resumed", {"session_id": request.session_id, "workflow_id": request.workflow_id, "status": status})
        trace_store.add(request.session_id, "human_approval_resolved", {"session_id": request.session_id, "workflow_id": request.workflow_id, "decision": request.decision, "reviewer_role": request.reviewer_role, "status": status})
        return ChatResumeResponse(
            session_id=request.session_id,
            workflow_id=request.workflow_id,
            status=status,
            answer=answer,
            resume_result={"accepted": True, "decision": request.decision, "idempotent_replay": idempotent_replay, "request_id": request_id, "reason": "approval_recorded"},
            workflow=workflow,
            business_recheck=recheck,
            session_state={
                "agent_version": "lesson-39-failure-attribution-feedback",
                "workflow": workflow,
                "trace": {"schema_version": TRACE_SCHEMA_VERSION, "event_count": len(trace_store.list(request.session_id)), "public_trace_only": True, "hidden_cot_exposed": False},
            },
        )

    def _blocked_resume(self, request: ChatResumeRequest, reason: str, business_recheck_payload: dict[str, Any] | None = None) -> ChatResumeResponse:
        """构造被阻断的恢复响应，把失败原因显式暴露给课程观察台。"""
        recheck = business_recheck_payload or {"passed": False, "reason": reason, "mismatches": {}}
        return ChatResumeResponse(
            session_id=request.session_id,
            workflow_id=request.workflow_id,
            status="blocked",
            answer="审批恢复没有通过校验，不能继续执行高风险售后动作。",
            resume_result={"accepted": False, "decision": request.decision, "idempotent_replay": False, "request_id": None, "reason": reason},
            workflow=None,
            business_recheck=recheck,
            session_state={
                "agent_version": "lesson-39-failure-attribution-feedback",
                "workflow": None,
                "trace": {"schema_version": TRACE_SCHEMA_VERSION, "event_count": len(trace_store.list(request.session_id)), "public_trace_only": True},
            },
        )
