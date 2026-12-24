"""业务工具执行层，负责生成工具事实和可观察记录。"""

from __future__ import annotations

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
from rag.knowledge import *
from tools.runtime_context import *
from tools.planning import estimate_tokens
from integrations.ecommerce_client import current_logistics_status, eval_order_from_ecommerce, order_fact_from_ecommerce
from observability.trace import trace_store

def get_order_detail(
    order_id: str | None,
    runtime_user_id: str,
    runtime_context: dict[str, Any] | None,
    *,
    business_only: bool = False,
    evaluation: bool = False,
) -> tuple[dict[str, Any] | None, ToolCallTrace]:
    """执行订单详情工具，并把工具开始、成功或失败写入公开 Trace。"""
    arguments = {"order_id": order_id}
    if order_id is None:
        return None, ToolCallTrace(
            tool_name="get_order_detail",
            arguments=arguments,
            output_summary="缺少订单号，不能查询订单。",
            status="error",
            error_type="missing_order_id",
            next_action="ask_clarification",
        )
    if evaluation:
        # 评测支持显式切换样例或真实接口模式；真实业务接口返回 HTTP 403/404/500 时禁止回退样例掩盖回归。
        order, allow_fixture = eval_order_from_ecommerce(order_id, runtime_user_id)
        if order is None and allow_fixture:
            order = find_context_order(runtime_context, order_id)
            source = "eval_fixture"
        else:
            source = "ecommerce_api"
    else:
        context_order = None if business_only else find_context_order(runtime_context, order_id)
        if context_order is not None and order_user_id(context_order):
            order = context_order
            source = "workflow_page_context"
        else:
            api_order = order_fact_from_ecommerce(order_id, runtime_user_id)
            order = (
                {**api_order, **context_order, "userId": order_user_id(api_order)}
                if (api_order and context_order)
                else api_order
            )
            source = "ecommerce_api"
    if (not order or not runtime_user_id.strip() or order_user_id(order) != runtime_user_id
            or order_no(order).lower() != order_id.lower()):
        return None, ToolCallTrace(
            tool_name="get_order_detail",
            arguments=arguments,
            output_summary=f"订单 {order_id} 没有通过当前用户归属校验。",
            status="error",
            error_type="owner_mismatch",
            source=source, owner_matched=False,
            risk_level="medium",
            next_action="transfer_to_human",
        )
    summary = f"订单 {order_no(order)} 状态 {order_status_label(order)}，商品 {item_names(order)[0]}。"
    return order, ToolCallTrace(tool_name="get_order_detail", arguments=arguments, output_summary=summary,
                                status="success", risk_level="low", source=source, owner_matched=True)

def get_order_logistics(order: dict[str, Any], *, runtime_user_id: str | None = None) -> ToolCallTrace:
    """业务接口可达时按当前身份重查物流；仅无容器离线评测回退使用 case 样例。"""
    if runtime_user_id is not None:
        order = {**order, "logisticsStatus": current_logistics_status(order_no(order), runtime_user_id)}
    return ToolCallTrace(
        tool_name="get_order_logistics",
        source="ecommerce_api" if runtime_user_id is not None else "eval_fixture",
        arguments={"order_id": order_no(order)},
        output_summary=f"物流状态 {logistics_status_label(order)}，订单状态 {order_status_label(order)}。",
        status="success",
        risk_level="low",
        next_action="answer_user",
    )
