"""Context Builder 跨轮可读取的字段。存储按课次和属主隔离。"""

from pydantic import BaseModel

from api.schemas import Intent


class SessionMemorySnapshot(BaseModel):
    last_order_id: str | None = None
    recent_intent: Intent | None = None
