"""轻量意图识别和参数提取。复杂执行计划会放到 planner 或 workflow。"""

from __future__ import annotations

import json
import os
import re
from datetime import date
from pathlib import Path
from typing import Any, Literal, TypedDict

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field

from api.schemas import *

def extract_order_id(user_message: str) -> str | None:
    """从用户消息里提取订单号，缺失时让上层进入澄清或记忆消歧。"""
    # 中文与英文字母在 Unicode \b 下同属单词字符，显式限定 ASCII 边界与订单前缀可兼容无空格输入并避免英文词误判。
    match = re.search(r"(?<![A-Za-z0-9_-])(?:SO-?\d[A-Za-z0-9_-]{5,}|ORD-?\d{4,})(?![A-Za-z0-9_-])", user_message, flags=re.IGNORECASE)
    return match.group(0) if match else None

def classify_intent(user_message: str) -> Intent:
    """用轻量规则识别本轮意图，避免高风险动作直接进入普通回答。"""
    if any(term in user_message for term in ["退款", "退钱", "退货", "取消订单"]):
        return "refund_request"
    if any(term in user_message for term in ["VIP", "会员", "黑卡", "权益", "补偿"]):
        return "member_query"
    if any(term in user_message for term in ["订单", "物流", "快递", "当前订单", "这个订单"]):
        return "order_query"
    return "general_chat"


def references_previous_order(message: str) -> bool:
    """仅把用户明确提到的上一笔订单交给记忆消歧。"""
    return any(term in message for term in ("刚才", "刚刚", "上一个", "那个订单", "这个订单", "这笔", "那笔"))
