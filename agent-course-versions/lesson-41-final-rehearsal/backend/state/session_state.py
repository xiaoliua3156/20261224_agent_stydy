"""第 41 课综合演练的全局与工作流持久化状态入口。

课程边界：
- 短期会话记忆与待澄清窗口走 `course_runtime.session_storage`（默认共享 Redis + AOF 持久化，空闲 TTL 淘汰）；
- 高风险售后 HITL Checkpoint 与审批恢复幂等记录走 `course_runtime.workflow_storage`（默认共享 Redis + Lua 原子幂等，存储故障 Fail-Closed 阻断）；
- 下方保留的反馈列表、评测回填集与高频 FAQ 进程内 L1 缓存仍为本地观察结构，真实生产中应分别落入业务关系库（MySQL）与多级缓存体系。
"""

from __future__ import annotations

from typing import Any

from api.schemas import FeedbackRecord
from course_runtime.workflow_storage import IdempotencyStorage, WorkflowCheckpointStorage

FEEDBACK_RECORDS: list[FeedbackRecord] = []
BACKFILLED_CASES: list[dict[str, Any]] = []
COMMON_HIT_CACHE: dict[str, dict[str, Any]] = {}
WORKFLOW_CHECKPOINTS = WorkflowCheckpointStorage(41)
SUBMITTED_ACTIONS = IdempotencyStorage(41)
