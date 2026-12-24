"""按会话属主、代次与请求轮次管理结构化快照。"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from threading import Lock
from typing import Generic, TypeVar
from uuid import uuid4

from pydantic import BaseModel, ValidationError
from redis import Redis, RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry

_PROCESS_ID = uuid4().hex[:12]
Snapshot = TypeVar("Snapshot", bound=BaseModel)

# KEYS[1] 是本课的会话键。ARGV[1] 是可信用户 ID，ARGV[2] 是重建会话时使用的新代次，
# ARGV[3] 是过期秒数，ARGV[4] 表示本轮是否明确指定订单。脚本一次完成认领和轮次分配。
# 安全前提：生产环境依赖商城网关签发不可猜测的随机 session_id（如 cs-<UUID>）并做会话属主鉴权；
# 此处 owner 失配时 DEL 重建用于防课程调试台复用会话号切账号导致跨用户串单。
# pending_order 标记已开始核验新订单。若核验或提交中断，下轮会屏蔽快照中的 last_order_id，
# 避免把“刚才那单”回退到上一笔已查过的订单。
_BEGIN = """
local key = KEYS[1]
if redis.call('HGET', key, 'owner') ~= ARGV[1] or not redis.call('HGET', key, 'generation') then
    redis.call('DEL', key)
    redis.call('HSET', key, 'owner', ARGV[1], 'generation', ARGV[2])
end
local turn = redis.call('HINCRBY', key, 'turn', 1)
local snapshot = redis.call('HGET', key, 'snapshot') or ''
local blocked = redis.call('HGET', key, 'pending_order') or '0'
if ARGV[4] == '1' then
    redis.call('HSET', key, 'pending_order', '1')
end
redis.call('EXPIRE', key, ARGV[3])
return {redis.call('HGET', key, 'generation'), turn, snapshot, blocked}
"""

# KEYS[1] 是同一会话键。ARGV[1] 是属主，ARGV[2] 是开始时读到的代次，ARGV[3] 是轮次，
# ARGV[4] 是新快照 JSON，ARGV[5] 是过期秒数。属主阻止跨用户写入；代次识别过期或换人后
# 重建的会话；轮次阻止较慢的旧请求覆盖后续请求。三项均匹配才写快照并解除 pending_order。
_COMMIT = """
local key = KEYS[1]
if redis.call('HGET', key, 'owner') ~= ARGV[1]
    or redis.call('HGET', key, 'generation') ~= ARGV[2]
    or redis.call('HGET', key, 'turn') ~= ARGV[3] then
    return 0
end
redis.call('HSET', key, 'snapshot', ARGV[4], 'pending_order', '0')
redis.call('EXPIRE', key, ARGV[5])
return 1
"""


@dataclass
class MemoryTurn(Generic[Snapshot]):
    """单轮请求读取到的会话记忆上下文与提交凭据。

    课程重点：
    - `generation`（会话代次）用于识别会话过期重建或调试台切换用户；
    - `number`（公开响应中对应 `turn`）记录当前代次内的递增轮次，防止慢请求覆盖新状态；
    - `read_status` 取值为 `hit` / `miss` / `unavailable`，区分正常命中、新会话与存储异常。
    """

    session_id: str
    owner: str
    snapshot: Snapshot
    generation: str = ""
    number: int = 0
    read_status: str = "unavailable"


@dataclass
class _LocalRecord:
    owner: str
    generation: str
    expires_at: float
    number: int = 0
    snapshot: str = ""
    pending_order: bool = False


class SessionStorage(Generic[Snapshot]):
    """各课独立定义结构化快照字段，共享存储统一负责属主隔离、条件提交和空闲过期。

    课程重点：生产环境不能把多轮指代线索放在单进程字典里，否则进程重启或多实例分发会丢失上下文；
    同时当 Redis 故障时必须显式返回 `unavailable` 并提示重建会话，不能静默回退到进程内存伪装保存成功。
    """

    def __init__(
        self, lesson: int, snapshot_type: type[Snapshot], *, backend: str | None = None
    ) -> None:
        self.lesson = lesson
        self.snapshot_type = snapshot_type
        self.backend = (backend or os.getenv("AGENT_SESSION_MEMORY_BACKEND") or "redis").strip().lower()
        raw_ttl = (os.getenv("AGENT_SESSION_MEMORY_TTL_SECONDS") or "1800").strip()
        try:
            self.ttl = int(raw_ttl)
        except ValueError as exc:
            raise ValueError("AGENT_SESSION_MEMORY_TTL_SECONDS 必须是正整数") from exc
        if self.ttl < 1:
            raise ValueError("AGENT_SESSION_MEMORY_TTL_SECONDS 必须是正整数")
        if self.backend not in {"redis", "memory"}:
            raise ValueError("AGENT_SESSION_MEMORY_BACKEND 只支持 redis 或 memory")
        self.namespace = (os.getenv("AGENT_SESSION_MEMORY_NAMESPACE") or "course").strip()
        # `_local` 仅服务显式指定 `AGENT_SESSION_MEMORY_BACKEND=memory` 的离线回归与单机对照实验；
        # 正常课件运行走下方 Redis，并使用 1 秒短超时 + 零重试避免存储抖动拖慢主对话链路。
        self._local: dict[str, _LocalRecord] = {}
        self._lock = Lock()
        self.redis = None
        if self.backend == "redis":
            self.redis = Redis.from_url(
                os.getenv("AGENT_SESSION_REDIS_URL", "redis://127.0.0.1:6379/0"),
                decode_responses=True,
                socket_connect_timeout=1,
                socket_timeout=1,
                retry=Retry(NoBackoff(), 0),
            )

    def key(self, session_id: str) -> str:
        """按命名空间、课次与会话 ID 构造隔离键，避免学员在不同课次复用同一 session_id 时串台。"""
        return f"{self.namespace}:lesson-{self.lesson:02d}:session:{session_id}"

    def begin(
        self, session_id: str, owner: str, *, explicit_order: bool = False
    ) -> MemoryTurn[Snapshot]:
        """原子认领当前用户的会话轮次并读取已有结构化快照。

        若上一轮明确查询了新订单但未成功提交（`pending_order_blocked=True`），
        本轮会屏蔽旧快照中的 `last_order_id`，避免“刚才那个订单”误回退到更早的订单。
        """
        generation = uuid4().hex
        turn = MemoryTurn(session_id, owner, self.snapshot_type())
        if not session_id.strip() or not owner.strip():
            return turn
        try:
            if self.redis is not None:
                generation, number, raw, pending_flag = self.redis.eval(
                    _BEGIN,
                    1,
                    self.key(session_id),
                    owner,
                    generation,
                    self.ttl,
                    int(explicit_order),
                )
                pending_order_blocked = pending_flag == "1"
            else:
                with self._lock:
                    now = time.monotonic()
                    record = self._local.get(session_id)
                    if record is None or record.expires_at <= now or record.owner != owner:
                        record = _LocalRecord(owner, generation, now + self.ttl)
                        self._local[session_id] = record
                    record.number += 1
                    record.expires_at = now + self.ttl
                    generation = record.generation
                    number = record.number
                    raw = record.snapshot
                    pending_order_blocked = record.pending_order
                    if explicit_order:
                        record.pending_order = True

            snapshot = self.snapshot_type.model_validate_json(raw) if raw else self.snapshot_type()
            # 课程快照统一约定用 `last_order_id` 保存最近一次已核验订单号；上一轮切单中断时将其清空。
            if pending_order_blocked and hasattr(snapshot, "last_order_id"):
                setattr(snapshot, "last_order_id", None)
            return MemoryTurn(
                session_id, owner, snapshot, generation, number, "hit" if raw else "miss"
            )
        except (RedisError, ValidationError):
            return turn

    def commit(self, turn: MemoryTurn[Snapshot]) -> str:
        """校验属主、会话代次与轮次后提交快照，返回 `saved` / `stale` / `unavailable`。"""
        if turn.read_status == "unavailable":
            return "unavailable"
        raw = turn.snapshot.model_dump_json()
        if self.redis is not None:
            try:
                saved = self.redis.eval(
                    _COMMIT,
                    1,
                    self.key(turn.session_id),
                    turn.owner,
                    turn.generation,
                    turn.number,
                    raw,
                    self.ttl,
                )
            except RedisError:
                return "unavailable"
            return "saved" if saved else "stale"
        with self._lock:
            now = time.monotonic()
            record = self._local.get(turn.session_id)
            if (
                record is None
                or record.expires_at <= now
                or record.owner != turn.owner
                or record.generation != turn.generation
                or record.number != turn.number
            ):
                return "stale"
            record.snapshot = raw
            record.pending_order = False
            record.expires_at = now + self.ttl
            return "saved"

    def report(self, turn: MemoryTurn[Snapshot], status: str, reference_used: bool) -> dict:
        """生成供调试台与客服网关消费的公开存储状态摘要（不含敏感业务正文）。"""
        report = {
            "backend": self.backend,
            "instance_id": f"{os.getpid()}-{_PROCESS_ID}",
            "read_status": turn.read_status,
            "commit_status": status,
            "reference_used": reference_used,
            "turn": turn.number or None,
            "new_session_required": status == "unavailable",
        }
        if report["new_session_required"]:
            report["next_session_id"] = f"cs-{uuid4().hex}"
        return report
