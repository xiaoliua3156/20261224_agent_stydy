"""HITL 恢复与 checkpoint 层，保护高风险售后动作的恢复、复核和幂等。"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
import secrets
from typing import Any, Literal
from course_runtime.course_logging import log_course_event
from course_runtime.workflow_storage import WorkflowStorageError

from api.schemas import *
from config.settings import TRACE_SCHEMA_VERSION
from integrations.ecommerce_client import order_fact_from_ecommerce
from observability.trace import public_trace_summary
from state.session_state import SUBMITTED_ACTIONS, WORKFLOW_CHECKPOINTS
from tools.runtime_context import logistics_status_from_order, order_no, order_status

def build_resume_token(session_id: str, workflow_id: str, order_id: str | None) -> str:
    """生成不可推导的随机 HITL 恢复令牌，避免仅凭会话号与订单号即可伪造恢复凭证。

    课程边界：令牌本身采用 `secrets.token_urlsafe` 随机签发并持久化于 Checkpoint；
    真实生产上线还需在网关或审批后台接入企业 RBAC 校验 `reviewer_id / reviewer_role` 的审批权限。
    """
    _ = (session_id, workflow_id, order_id)
    return f"resume-{secrets.token_urlsafe(16)}"


def _order_amount_text(order: dict[str, Any]) -> str:
    """保存原始金额文本，零元与未提供金额分别记录。"""
    for field in ("totalAmount", "amount", "payAmount"):
        value = order.get(field)
        if value is not None and value != "":
            return str(value)
    return ""


def _amounts_match(frozen: Any, current: str) -> bool:
    if current == "":
        return frozen == ""
    try:
        before = Decimal(str(frozen))
        after = Decimal(current)
    except InvalidOperation:
        return False
    return before.is_finite() and after.is_finite() and before == after


def freeze_workflow_fields(request: ChatRequest, order: dict[str, Any] | None) -> dict[str, Any]:
    """冻结审批前的关键业务事实，恢复时用来检查订单状态是否漂移。"""
    return {
        "runtime_user_id": request.runtime_user_id,
        "amount": _order_amount_text(order or {}),
        "order_id": order_no(order) if order else None,
        "order_status": order_status(order) if order else None,
        "logistics_status": logistics_status_from_order(order) if order else None,
    }


def business_recheck(checkpoint: dict[str, Any]) -> dict[str, Any]:
    """恢复 workflow 前复核冻结事实，防止审批期间订单状态变化后继续执行。"""
    frozen = checkpoint["frozen_fields"]
    order_id = frozen.get("order_id")
    current_order = order_fact_from_ecommerce(order_id, str(frozen["runtime_user_id"])) if order_id else None
    # 恢复时必须取得当前订单；暂停时的快照只用来核对旧值。
    if current_order is None:
        return {"passed": False, "reason": "order_not_found", "mismatches": {"order_id": {"frozen": order_id, "current": None}}}
    mismatches: dict[str, Any] = {}
    current_values = {
        "order_status": order_status(current_order),
        "logistics_status": logistics_status_from_order(current_order),
    }
    for field in ("order_status", "logistics_status"):
        if frozen.get(field) != current_values.get(field):
            mismatches[field] = {"frozen": frozen.get(field), "current": current_values.get(field)}
    # 旧审批记录把金额保存在暂停时的订单快照中。
    before = frozen["amount"] if "amount" in frozen else _order_amount_text(checkpoint.get("order_snapshot") or {})
    after = _order_amount_text(current_order)
    if not _amounts_match(before, after):
        mismatches["amount"] = {"frozen": before, "current": after}
    return {"passed": not mismatches, "reason": None if not mismatches else "business_fact_drift", "mismatches": mismatches}


def build_refund_workflow_checkpoint(
    *,
    request: ChatRequest,
    order: dict[str, Any] | None,
    order_id: str | None,
    citations: list[Citation],
    extra_workflow_fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """组装并持久化未发货退款 HITL checkpoint（默认写入共享 Redis，支持跨实例审批恢复）。"""
    resolved_order_id = order_no(order) if order else order_id
    # 课程重点：幂等键绑定“售后动作类型 + 订单号”而非 session_id，避免会话记忆 Fail-Open 换号后同一订单被重复申请；
    # 生产最终防重仍需下游售后业务表唯一索引（如 order_no + active_action）兜底。
    business_idempotency_key = (
        f"hitl:unshipped_refund:{resolved_order_id}"
        if resolved_order_id
        else f"hitl:{request.session_id}:missing"
    )
    workflow: dict[str, Any] = {
        "workflow_id": f"wf-{request.session_id}",
        "workflow_type": "unshipped_refund",
        "status": "paused",
        "pending_action": "require_approval",
        "order_id": resolved_order_id,
        "resume_token": build_resume_token(request.session_id, f"wf-{request.session_id}", resolved_order_id),
        "approval_id": f"appr-{request.session_id}",
        "idempotency_key": business_idempotency_key,
        "frozen_fields": freeze_workflow_fields(request, order),
    }
    if extra_workflow_fields:
        workflow.update(extra_workflow_fields)
    WORKFLOW_CHECKPOINTS.save(
        request.session_id,
        workflow["workflow_id"],
        {
            "workflow": workflow,
            "frozen_fields": workflow["frozen_fields"],
            "resume_token": workflow["resume_token"],
            "idempotency_key": workflow["idempotency_key"],
            "citations": [citation.model_dump() for citation in citations],
            "order_snapshot": order,
        },
    )
    return workflow


def blocked_resume_response(
    request: ChatResumeRequest,
    reason: str,
    trace_store: Any,
    business_recheck_payload: dict[str, Any] | None = None,
) -> ChatResumeResponse:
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
            "agent_version": "lesson-41-final-rehearsal",
            "workflow": None,
            "trace": {"schema_version": TRACE_SCHEMA_VERSION, "event_count": len(trace_store.list(request.session_id)), "public_trace_only": True},
        },
    )


def resume_from_checkpoint(request: ChatResumeRequest, trace_store: Any) -> ChatResumeResponse:
    """恢复暂停的 HITL workflow，校验令牌、复核业务事实并保持跨实例原子幂等。

    课程重点：高风险审批恢复走 Fail-Closed 策略——当 Checkpoint 或幂等存储不可达时直接阻断提交，
    绝不静默退回单机内存字典无保护执行售后动作。
    """
    try:
        checkpoint = WORKFLOW_CHECKPOINTS.load(request.session_id, request.workflow_id)
    except WorkflowStorageError:
        log_course_event("RESUME_BLOCKED", "工作流 Checkpoint 存储不可用，阻断恢复", teaching=True, reason="checkpoint_store_unavailable")
        return blocked_resume_response(request, "checkpoint_store_unavailable", trace_store)
    log_course_event("RESUME_CHECKPOINT", "已查找待恢复工作流 Checkpoint", teaching=True, workflow_id=request.workflow_id, found=checkpoint is not None)
    if checkpoint is None:
        return blocked_resume_response(request, "checkpoint_not_found", trace_store)
    if checkpoint["resume_token"] != request.resume_token:
        log_course_event("RESUME_BLOCKED", "恢复令牌校验失败", teaching=True, reason="invalid_resume_token")
        return blocked_resume_response(request, "invalid_resume_token", trace_store)

    frozen_owner = str((checkpoint.get("frozen_fields") or {}).get("runtime_user_id") or "")
    if request.runtime_user_id and frozen_owner and request.runtime_user_id != frozen_owner:
        log_course_event("RESUME_BLOCKED", "恢复请求属主与冻结快照不一致", teaching=True, reason="owner_mismatch")
        return blocked_resume_response(request, "owner_mismatch", trace_store)

    workflow = dict(checkpoint["workflow"])
    current_status = str(workflow.get("status") or "")
    idempotency_key = checkpoint["idempotency_key"]

    # 1. 已进入终态的审批单：仅允许已批准单的同决策幂等重放（先于业务复核，避免首次提单后订单状态推进误伤合法重放）；
    #    对“先拒绝再批准”或“先批准再拒绝”等跨终态篡改一律返回 workflow_not_paused 阻断。
    if current_status == "completed":
        if request.decision != "approved":
            log_course_event("RESUME_BLOCKED", "工作流已完成批准，拒绝逆向篡改审批结果", teaching=True, reason="workflow_not_paused")
            return blocked_resume_response(request, "workflow_not_paused", trace_store)
        try:
            _, claimed = SUBMITTED_ACTIONS.claim_once(
                idempotency_key,
                {"request_id": f"refund-{request.workflow_id}"},
            )
        except WorkflowStorageError:
            log_course_event("RESUME_BLOCKED", "幂等存储不可用，阻断售后动作提交", teaching=True, reason="idempotency_store_unavailable")
            return blocked_resume_response(request, "idempotency_store_unavailable", trace_store)
        recheck = checkpoint.get("last_recheck") or {"passed": True, "reason": None, "mismatches": {}}
        idempotent_replay = True
        status: Literal["completed", "paused", "rejected", "blocked"] = "completed"
        workflow["status"] = "completed"
        workflow["pending_action"] = "approval_accepted"
        answer = "售后主管已批准模拟退款申请，系统记录审批通过；本课程版本不执行真实资金退款。"
        request_id: str | None = claimed["request_id"]
    elif current_status != "paused":
        log_course_event("RESUME_BLOCKED", "工作流不处于待审批暂停状态，拒绝重复推进", teaching=True, reason="workflow_not_paused", current_status=current_status)
        return blocked_resume_response(request, "workflow_not_paused", trace_store)
    else:
        # 2. 即使当前会话是新暂停单（例如会话记忆 Fail-Open 换号后用户就同一订单重新发起申请），
        #    若业务级幂等键已被先前会话消费，也直接走幂等重放，不重复生成新申请号。
        already_claimed = False
        if request.decision == "approved":
            try:
                already_claimed = SUBMITTED_ACTIONS.is_claimed(idempotency_key)
            except WorkflowStorageError:
                log_course_event("RESUME_BLOCKED", "幂等存储不可用，阻断售后动作提交", teaching=True, reason="idempotency_store_unavailable")
                return blocked_resume_response(request, "idempotency_store_unavailable", trace_store)

        if already_claimed and request.decision == "approved":
            recheck = {"passed": True, "reason": None, "mismatches": {}}
        else:
            recheck = business_recheck(checkpoint)
            log_course_event("BUSINESS_RECHECK", "恢复前业务事实复核完成", teaching=True, passed=recheck.get("passed"), reason=recheck.get("reason"))
            if not recheck["passed"]:
                return blocked_resume_response(
                    request,
                    str(recheck.get("reason") or "business_fact_drift"),
                    trace_store,
                    business_recheck_payload=recheck,
                )

        if request.decision == "approved":
            workflow["status"] = "completed"
            workflow["pending_action"] = "approval_accepted"
            answer = "售后主管已批准模拟退款申请，系统记录审批通过；本课程版本不执行真实资金退款。"
            status = "completed"
            allowed_statuses: tuple[str, ...] = ("paused", "completed")
        elif request.decision == "rejected":
            workflow["status"] = "rejected"
            workflow["pending_action"] = "approval_rejected"
            answer = "售后主管已拒绝本次模拟退款申请，Agent 只能把结果告知用户，不能绕过人工审批。"
            status = "rejected"
            allowed_statuses = ("paused",)
        else:
            workflow["status"] = "paused"
            workflow["pending_action"] = "need_more_info"
            answer = "售后主管要求补充信息，workflow 继续暂停，等待用户或客服补齐材料。"
            status = "paused"
            allowed_statuses = ("paused",)

        updated_checkpoint = {
            **checkpoint,
            "workflow": workflow,
            "last_recheck": recheck,
        }
        try:
            transitioned = WORKFLOW_CHECKPOINTS.compare_and_save(
                request.session_id,
                request.workflow_id,
                updated_checkpoint,
                allowed_statuses=allowed_statuses,
            )
        except WorkflowStorageError:
            log_course_event("RESUME_BLOCKED", "工作流 Checkpoint 状态写回不可用，阻断恢复", teaching=True, reason="checkpoint_store_unavailable")
            return blocked_resume_response(request, "checkpoint_store_unavailable", trace_store)
        if not transitioned:
            log_course_event("RESUME_BLOCKED", "工作流状态已被并发请求推进，阻断冲突决策", teaching=True, reason="workflow_not_paused")
            return blocked_resume_response(request, "workflow_not_paused", trace_store)

        try:
            if request.decision == "approved":
                # 通过 Redis Lua 原子 SET NX 语义抢占幂等键，保证多实例并发重放只生成一次业务申请号。
                idempotent_replay, claimed = SUBMITTED_ACTIONS.claim_once(
                    idempotency_key,
                    {"request_id": f"refund-{request.workflow_id}"},
                )
                request_id = claimed["request_id"]
            else:
                idempotent_replay = SUBMITTED_ACTIONS.is_claimed(idempotency_key)
                request_id = None
        except WorkflowStorageError:
            # 幂等写回异常时尽力把刚推进的 Checkpoint 恢复为原暂停快照，严格保持 Fail-Closed 原子语义。
            try:
                WORKFLOW_CHECKPOINTS.save(request.session_id, request.workflow_id, checkpoint)
            except WorkflowStorageError:
                pass
            log_course_event("RESUME_BLOCKED", "幂等存储不可用，阻断售后动作提交", teaching=True, reason="idempotency_store_unavailable")
            return blocked_resume_response(request, "idempotency_store_unavailable", trace_store)

    log_course_event("IDEMPOTENCY_CHECK", "恢复请求已进入幂等保护", teaching=True, idempotency_key=idempotency_key, idempotent_replay=idempotent_replay, decision=request.decision)

    trace_store.add(
        request.session_id,
        "workflow_resumed",
        {
            "session_id": request.session_id,
            "workflow_id": request.workflow_id,
            "pending_action": workflow["pending_action"],
            "status": status,
        },
    )
    trace_store.add(
        request.session_id,
        "human_approval_resolved",
        {
            "session_id": request.session_id,
            "workflow_id": request.workflow_id,
            "decision": request.decision,
            "reviewer_role": request.reviewer_role,
            "status": status,
        },
    )
    cost_summary = {
        "schema_version": "cost_summary_v1",
        "path_type": "hitl_resume_path",
        "model_calls": {"route_planner": 0, "final_answer": 0, "extra_reasoning": 0},
        "tool_call_count": 0,
        "business_tool_call_count": 0,
        "rag": {"needs_rag": False, "hit_count": 0, "cache_hit": False},
        "workflow": {"used_langgraph": True, "workflow_id": request.workflow_id, "hitl_required": False, "status": status},
        "safety_boundary": {
            "cost_control_does_not_skip_business_facts": True,
            "cost_control_does_not_skip_hitl": True,
            "not_finops_or_billing_system": True,
        },
    }
    trace_store.add(request.session_id, "cost_recorded", cost_summary)
    return ChatResumeResponse(
        session_id=request.session_id,
        workflow_id=request.workflow_id,
        status=status,
        answer=answer,
        resume_result={
            "accepted": True,
            "decision": request.decision,
            "idempotent_replay": idempotent_replay,
            "request_id": request_id,
            "reason": "approval_recorded",
        },
        workflow=workflow,
        business_recheck=recheck,
        session_state={
            "agent_version": "lesson-41-final-rehearsal",
            "workflow": workflow,
            "cost_summary": cost_summary,
            "trace": public_trace_summary(request.session_id),
        },
    )
