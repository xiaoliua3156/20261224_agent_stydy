"""第 28 课：Agent 编排层。每课只在这里串联已经长出的模块。"""

from __future__ import annotations

from course_runtime.course_logging import log_course_event, observe_chat

from typing import Any, Literal

from api.schemas import *
from config.settings import *
from tools.runtime_context import *
from integrations.ecommerce_client import *
from tools.contracts import *
from tools.planning import *
from tools.tool_runtime import *
from models.answer_client import compose_grounded_answer
from policies.after_sale_policy import *
from workflows.after_sale_workflow import WORKFLOW, AfterSaleWorkflowState


class Lesson28Agent:
    """第 28 课：未发货退款先查订单，再查规则，只产出申请资格。"""

    def __init__(self) -> None:
        """初始化课程对象需要的协作模块，让 main.py 保持薄入口。"""
        self._message_count_by_session: dict[str, int] = {}

    @observe_chat
    def chat(self, request: ChatRequest) -> ChatResponse:
        """处理聊天请求并交给 Agent 编排。"""
        load_course_env()
        self._message_count_by_session[request.session_id] = self._message_count_by_session.get(request.session_id, 0) + 1
        message_count = self._message_count_by_session[request.session_id]
        intent = classify_intent(request.user_message)
        log_course_event("INTENT_CLASSIFIED", "已识别未发货退款意图", teaching=True, intent=intent)
        # 低风险只读订单与物流查询直接走工具核验，不进入高风险售后 StateGraph，也不绑定售后政策引用。
        if intent == "order_query":
            order_id = extract_order_id(request.user_message) or related_order_hint(runtime_context(request))
            if not order_id:
                return self._response(
                    request=request,
                    message_count=message_count,
                    intent=intent,
                    answer="请先提供要查询的订单号，我会为你核验当前登录用户下的订单与物流状态。",
                    tool_calls=[],
                    citations=[],
                    assessment=None,
                    workflow=None,
                    next_action="ask_clarification",
                )
            order, order_call = load_order(order_id, request.runtime_user_id, runtime_context(request), business_only=True)
            if order is None:
                return self._response(
                    request=request,
                    message_count=message_count,
                    intent=intent,
                    answer=f"没有查到当前登录用户可访问的订单 {order_id}，如需进一步核实可转人工客服处理。",
                    tool_calls=[order_call],
                    citations=[],
                    assessment=None,
                    workflow=None,
                    next_action="transfer_to_human",
                )
            if is_refund_progress_query(request.user_message):
                refund_status = str(order.get("refundStatus") or order.get("refund_status") or "").strip()
                if refund_status:
                    return self._response(
                        request=request,
                        message_count=message_count,
                        intent=intent,
                        answer=f"已核验订单 {order_no(order)}，当前退款进度状态为：{refund_status}。",
                        tool_calls=[order_call],
                        citations=[],
                        assessment=None,
                        workflow=None,
                        next_action="answer_user",
                    )
                return self._response(
                    request=request,
                    message_count=message_count,
                    intent=intent,
                    answer=f"已核验订单 {order_no(order)}（订单状态 {order_status(order)}），当前版本尚未接入独立退款记录查询工具，暂无法核实退款审核与到账进度，已为你标记转人工客服查询。",
                    tool_calls=[order_call],
                    citations=[],
                    assessment=None,
                    workflow=None,
                    next_action="transfer_to_human",
                )
            logistics_call = load_logistics(order, request.runtime_user_id)
            return self._response(
                request=request,
                message_count=message_count,
                intent=intent,
                answer=f"我帮你查到了，{order_call.observation.summary}{logistics_call.observation.summary}",
                tool_calls=[order_call, logistics_call],
                citations=[],
                assessment=None,
                workflow=None,
                next_action="answer_user",
            )
        workflow_state = WORKFLOW.run(request)
        log_course_event("WORKFLOW_COMPLETED", "未发货退款流程已停在提交前边界", teaching=True, current_node=workflow_state["current_node"], eligibility=workflow_state["assessment"].eligibility_status)
        assessment = workflow_state["assessment"]
        assert assessment is not None
        workflow = self._workflow_summary(workflow_state)
        next_action: NextAction = "ask_clarification" if assessment.eligibility_status == "needs_clarification" else "transfer_to_human"
        answer = workflow_state["answer"]
        return self._response(
            request=request,
            message_count=message_count,
            intent=intent,
            answer=answer,
            tool_calls=workflow_state["tool_calls"],
            citations=workflow_state["citations"],
            assessment=assessment,
            workflow=workflow,
            next_action=next_action,
        )

    @staticmethod
    def _workflow_summary(state: AfterSaleWorkflowState) -> WorkflowSummary:
        """把 LangGraph 状态压缩成前端可观察的 workflow 摘要。"""
        return WorkflowSummary(
            workflow_id=state["workflow_id"],
            workflow_type=state["workflow_type"],
            status=state["status"],
            current_node=state["current_node"],
            pending_action=state["pending_action"],
            node_history=state["node_history"],
            used_langgraph=True,
            boundary="未发货退款工作流只判断是否可准备申请；本课不提交申请、不审批、不返回 resume_token。",
        )

    def _response(
        self,
        *,
        request: ChatRequest,
        message_count: int,
        intent: Intent,
        answer: str,
        tool_calls: list[ToolCallRecord],
        citations: list[Citation],
        assessment: HighRiskAssessment | None,
        workflow: WorkflowSummary | None,
        next_action: NextAction,
    ) -> ChatResponse:
        """把内部评估或工作流状态组装成课程 API 的公开响应。"""
        model_result = compose_grounded_answer(
            user_message=request.user_message,
            deterministic_answer=answer,
            facts={"assessment": assessment, "tool_calls": tool_calls},
            citations=citations,
            workflow=workflow if "workflow" in locals() else None,
            risk_level="high" if intent in {"refund_request", "return_request"} else "low",
            next_action=next_action,
        )
        answer = model_result.answer

        session_state = {
            "agent_version": "lesson-28-unshipped-refund-workflow",
            "message_count": message_count,
            "model_answer": model_result.model_dump(),
            "runtime_context": {
                "user_id": request.runtime_user_id,
                "nickname": request.runtime_nickname,
                "member_level": request.runtime_member_level,
                "risk_level": request.runtime_risk_level,
                "page_context": public_runtime_context(request),
            },
            "after_sale": {
                "assessment": assessment.model_dump() if assessment else None,
                "write_actions_blocked": True,
            },
            "workflow": workflow.model_dump() if workflow else None,
            "next_gap": "未发货退款流程已经能判断能不能发起申请；签收后退货还要看时间、商品和原因，下一课再展开。",
        }
        return ChatResponse(
            session_id=request.session_id,
            answer=answer,
            intent=intent,
            citations=citations,
            tool_calls=tool_calls,
            after_sale_assessment=assessment,
            workflow=workflow,
            next_action=next_action,
            risk_level="high" if intent in {"refund_request", "return_request"} else "low",
            needs_human_approval=True if intent in {"refund_request", "return_request"} else False,
            reasoning_summary=[
                "未发货退款进入 LangGraph StateGraph，而不是交给自由 Agent 自己拼步骤。",
                "固定节点依次完成订单校验、物流读取、未发货退款政策检索和资格判断。",
                "本课还没有 HITL、/chat/resume、Checkpoint 或幂等提交。",
            ],
            session_state=session_state,
        )

def health() -> dict[str, str]:
    """返回当前课程健康状态。"""
    return {"status": "ok", "lesson": "28"}

def capabilities() -> dict[str, Any]:
    """返回当前课程能力开关。"""
    return load_agent_capabilities()

def chat(request: ChatRequest) -> ChatResponse:
    """处理聊天请求并交给 Agent 编排。"""
    return agent.chat(request)
