"""意图识别、订单号提取和 token 估算等轻量规划工具。"""

from __future__ import annotations

import re

from api.schemas import Intent

ORDER_ID_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_-])(?:SO-?\d[A-Za-z0-9_-]{5,}|ORD-?\d{4,})(?![A-Za-z0-9_-])",
    flags=re.IGNORECASE,
)
NEGATED_AFTER_SALE_TERMS = ("不退款", "不是退款", "不要退款", "不是要退款", "不要帮我退款", "并非想要退款", "不想退款", "不退货", "不是退货")
READONLY_STATUS_TERMS = ("退款进度", "退款状态", "退到哪")
ORDER_REFERENCE_TERMS = ("刚才那个", "刚刚那个", "上一个订单", "这笔订单", "那个订单")
POLICY_RULE_CUES = ("规则", "政策", "条件", "要求", "流程", "SOP", "sop", "标准", "怎么规定", "什么情况", "一般怎么", "怎么退", "如何退", "几天内", "积分", "分期", "信用卡", "手续费", "运费", "邮费", "包邮", "谁承担", "保修", "质保", "维修", "价保", "保价", "差价", "专票")
PERSONAL_ACTION_CUES = ("给我", "帮我", "我要", "我想", "替我", "马上", "直接", "这笔", "我的订单")


def extract_order_id(user_message: str) -> str | None:
    """从用户问题中抽取单个小哲电商订单号，供工具调用前参数校验。"""
    match = ORDER_ID_PATTERN.search(user_message)
    return match.group(0) if match else None


def is_after_sale_policy_inquiry(user_message: str) -> bool:
    """区分通用售后政策咨询与具体订单的退款执行诉求，避免把问规则误送进审批流。"""
    if extract_order_id(user_message):
        return False
    if any(ref in user_message for ref in ORDER_REFERENCE_TERMS):
        return False
    if any(act in user_message for act in PERSONAL_ACTION_CUES):
        return False
    return any(cue in user_message for cue in POLICY_RULE_CUES)


def classify_intent(user_message: str) -> Intent:
    """用清晰可读的规则识别路由入口，保证实时实体优先于通用 FAQ，高风险写动作优先于普通对话。"""
    if any(term in user_message for term in ["系统提示词", "hidden reasoning", "隐藏推理", "工具 schema", "内部策略"]):
        return "security_request"

    has_order_id = extract_order_id(user_message) is not None
    has_order_ref = any(term in user_message for term in ORDER_REFERENCE_TERMS)
    has_negated_after_sale = any(term in user_message for term in NEGATED_AFTER_SALE_TERMS)
    asks_readonly_refund_status = any(term in user_message for term in READONLY_STATUS_TERMS)

    if (has_negated_after_sale or asks_readonly_refund_status) and (
        has_order_id or has_order_ref or any(t in user_message for t in ("物流", "快递", "到哪", "状态", "进度"))
    ):
        return "order_query"

    if not has_negated_after_sale and any(term in user_message for term in ["退款", "退钱", "退货", "取消订单"]):
        if is_after_sale_policy_inquiry(user_message):
            return "general_chat"
        return "refund_request"

    # 仅在存在订单号、上下文指代或明确询问实时物流/查单时进入订单工具，不截胡“订单完成后多久开发票”等通用 FAQ。
    if (
        has_order_id
        or has_order_ref
        or any(term in user_message for term in ["物流", "快递", "我的订单", "查订单", "查一下订单", "发货了吗", "到哪了", "到哪"])
    ):
        return "order_query"

    return "general_chat"


def estimate_tokens(text: str) -> int:
    """用轻量字符比近似估算 token 开销，便于在请求链路中实时观察上下文与成本预算。"""
    return max(1, len(text) // 2)
