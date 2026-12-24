"""审批的冻结状态独立于短期会话记忆。"""

from typing import Any

# 课程边界：高风险审批 checkpoint 与幂等记录在本课仍为进程内演示结构，与 SessionStorage 的 Redis 会话记忆分治（第 41 课综合总演习迁入共享 Redis）。
WORKFLOW_CHECKPOINTS: dict[tuple[str, str], dict[str, Any]] = {}
SUBMITTED_ACTIONS: dict[str, dict[str, Any]] = {}
