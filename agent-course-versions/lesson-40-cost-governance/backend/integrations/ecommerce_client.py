"""小哲电商业务后端访问层。"""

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

from config.settings import ecommerce_base_url
from tools.runtime_context import *

def delegated_service_headers(current_user_id: str | None) -> dict[str, str]:
    """课程 Agent 只用可信 Runtime Context 用户构造服务身份头。"""
    user_id = str(current_user_id or "").strip()
    token = os.getenv(
        "AGENT_ECOMMERCE_SERVICE_TOKEN",
        os.getenv("AGENT_SERVICE_AUTH_TOKEN", "course-debug-agent-service"),
    ).strip()
    if not user_id or not token:
        return {}
    return {"X-Agent-Service-Token": token, "X-Agent-User-Id": user_id}

def ecommerce_get(
    path: str,
    *,
    delegated_user_id: str | None = None,
) -> dict[str, Any] | list[Any] | None:
    """封装小哲电商业务后端 GET 调用，统一处理超时、异常和离线降级。"""
    response = httpx.get(
        f"{ecommerce_base_url()}{path}",
        headers=delegated_service_headers(delegated_user_id),
        timeout=5,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or payload.get("success") is not True:
        return None
    return payload.get("data")

def order_fact_from_ecommerce(target_order_no: str, current_user_id: str) -> dict[str, Any] | None:
    """把业务接口返回值整理成工具事实，避免 Agent 直接消费松散 HTTP 响应。"""
    try:
        order = ecommerce_get(f"/api/orders/{target_order_no}", delegated_user_id=current_user_id)
    except Exception:
        return None
    return order if isinstance(order, dict) else None


def eval_order_from_ecommerce(target_order_no: str, current_user_id: str) -> tuple[dict[str, Any] | None, bool]:
    """评测查单：区分样例评测、真实接口评测与无容器离线回退，真实接口返回 HTTP 4xx/5xx 时禁止用样例掩盖回归。"""
    eval_mode = os.getenv("AGENT_EVAL_MODE", "auto").strip().lower()
    if eval_mode == "fixture" or os.getenv("AGENT_COURSE_OFFLINE_FACTS") == "1":
        return None, True
    require_live = eval_mode == "live" or os.getenv("AGENT_EVAL_REQUIRE_LIVE_API") == "1"
    try:
        order = ecommerce_get(f"/api/orders/{target_order_no}", delegated_user_id=current_user_id)
    except httpx.TransportError:
        return None, not require_live
    except httpx.HTTPStatusError:
        return None, False
    except Exception:
        return None, False
    if isinstance(order, dict):
        return order, False
    return None, not require_live

def current_logistics_status(order_id: str, runtime_user_id: str) -> str:
    """按当前身份重查物流明细；明细不可用时显式说明未知。"""
    try:
        result = ecommerce_get(f"/api/orders/{order_id}/logistics", delegated_user_id=runtime_user_id)
    except (httpx.HTTPError, ValueError):
        return "UNKNOWN"
    if not isinstance(result, dict) or result.get("orderNo", order_id) != order_id:
        return "UNKNOWN"
    return str(result.get("status") or "UNKNOWN")
