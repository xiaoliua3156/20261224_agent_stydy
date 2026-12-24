"""意图识别、订单号提取和 token 估算等轻量规划工具。"""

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

def classify_intent(user_message: str) -> Intent:
    """用简单可读规则做课程级意图识别，展示路由入口而不隐藏在模型黑箱里。"""
    if any(term in user_message for term in ["退款", "退钱", "退货", "取消订单"]):
        return "refund_request"
    if any(term in user_message for term in ["订单", "物流", "当前订单", "刚才那个"]):
        return "order_query"
    return "general_chat"

def extract_order_ids(text: str) -> list[str]:
    """从长上下文中抽取多个订单号，支持上下文压缩里的相关性评分。"""
    return re.findall(r"(?<![A-Za-z0-9_-])(?:SO-?\d[A-Za-z0-9_-]{5,}|ORD-?\d{4,})(?![A-Za-z0-9_-])", text, flags=re.IGNORECASE)

def estimate_tokens(text: str) -> int:
    """用近似 token 估算驱动课程里的压缩决策，强调成本和窗口不是玄学。"""
    return max(1, len(text) // 2)


def references_previous_order(message: str) -> bool:
    """仅把用户明确提到的上一笔订单交给记忆消歧。"""
    return any(term in message for term in ("刚才", "刚刚", "上一个", "那个订单", "这个订单", "这笔", "那笔"))
