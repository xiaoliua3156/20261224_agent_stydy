"""第 28 课：工具规划和意图识别。这里决定走只读工具、澄清还是高风险边界。"""

from __future__ import annotations

import re
from typing import Any

from api.schemas import *
from tools.contracts import *
from tools.runtime_context import *
from integrations.ecommerce_client import *


def extract_order_id(user_message: str) -> str | None:
    """从用户消息中提取订单号。"""
    # Python 的 Unicode `\b` 会把中文和英文字母都视为单词字符，订单号紧贴中文时反而匹配不到。
    # 这里改用 ASCII 显式边界，并只接受小哲电商真实使用的 SO 订单号格式，避免误抓 SKU 或订单号尾段。
    match = re.search(r"(?<![A-Za-z0-9_-])(?:SO-?\d[A-Za-z0-9_-]{5,}|ORD-?\d{4,})(?![A-Za-z0-9_-])", user_message, flags=re.IGNORECASE)
    return match.group(0) if match else None

NEGATED_AFTER_SALE_TERMS = ("不退款", "不是退款", "不要退款", "不是要退款", "不要帮我退款", "并非想要退款", "不想退款", "不退货", "不是退货")
REFUND_PROGRESS_TERMS = ("退款进度", "退款状态", "退到哪", "退款到哪", "退钱到哪")
READONLY_ORDER_TERMS = ("物流", "快递", "到哪", "发货", "订单状态", *REFUND_PROGRESS_TERMS)


def is_refund_progress_query(user_message: str) -> bool:
    """识别用户是否在查询已有退款申请的处理或到账进度。"""
    return any(term in user_message for term in REFUND_PROGRESS_TERMS)


def classify_intent(user_message: str) -> Intent:
    """识别本轮意图，把低风险只读订单物流查询与高风险售后流程分开。"""
    has_negated_after_sale = any(term in user_message for term in NEGATED_AFTER_SALE_TERMS)
    asks_readonly_status = is_refund_progress_query(user_message)
    if (has_negated_after_sale or asks_readonly_status) and any(term in user_message for term in READONLY_ORDER_TERMS):
        return "order_query"
    if not has_negated_after_sale:
        if any(term in user_message for term in ["退货", "寄回", "7天无理由", "七天无理由"]):
            return "return_request"
        if any(term in user_message for term in ["退款", "退钱", "取消订单", "直接给我退", "补偿", "赔付"]):
            return "refund_request"
    if any(term in user_message for term in READONLY_ORDER_TERMS) or ("订单" in user_message and extract_order_id(user_message)):
        return "order_query"
    return "unknown"
