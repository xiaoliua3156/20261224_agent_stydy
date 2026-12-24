"""高风险售后 HITL Checkpoint 与原子幂等记录存储（默认共享 Redis，离线测试可切 memory）。

课程重点：
1. 与低风险 Session Memory（Redis 故障时可 Fail-Open 降级继续显式查单）不同，高风险退款审批的
   Checkpoint 与幂等键属于资金/售后写操作保护边界，存储不可用时必须 Fail-Closed 阻断提交，
   绝不能静默退回单进程字典导致多实例重复提单或跳过冻结事实复核。
2. 幂等登记采用 Redis Lua 原子 `SET NX EX` 语义：多实例并发收到同一审批恢复请求时，
   只有一个请求会返回 `idempotent_replay=False`，其余并发重放原样返回首次 `request_id`。
"""

from __future__ import annotations

from collections.abc import Iterator, MutableMapping
import json
import os
from threading import Lock
from typing import Any
from urllib.parse import quote, unquote

from redis import Redis, RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry

# KEYS[1] 为幂等键；ARGV[1] 为首次提交结果 JSON；ARGV[2] 为保留秒数。
# 若键已存在则原子返回 {1, 已存结果}（标记为幂等重放）；否则写入并返回 {0, 本次结果}。
# 课程边界：本课用单阶段原子占位记录（一次性 claim_once）演示跨实例防重，
# 大规模生产环境可进一步扩展为带持有者令牌的 in_progress / completed 三态幂等锁。
_CLAIM_IDEMPOTENCY = """
local existing = redis.call('GET', KEYS[1])
if existing then
    return {1, existing}
end
redis.call('SET', KEYS[1], ARGV[1], 'EX', ARGV[2])
return {0, ARGV[1]}
"""

# KEYS[1] 为 Checkpoint 键；ARGV[1] 为新 Checkpoint JSON；ARGV[2] 为 TTL 秒数；ARGV[3] 为允许推进的旧 status JSON 数组。
# 通过 Lua 原子核对旧 workflow.status 再覆写终态，彻底阻断“先拒绝再批准”或并发异构决策互相覆盖。
_COMPARE_AND_SAVE_CHECKPOINT = """
local raw = redis.call('GET', KEYS[1])
if not raw then
    return 0
end
local ok, current = pcall(cjson.decode, raw)
if not ok or type(current) ~= 'table' then
    return 0
end
local wf = current['workflow']
local status = type(wf) == 'table' and wf['status'] or ''
local allowed = cjson.decode(ARGV[3])
local matched = false
for _, item in ipairs(allowed) do
    if status == item then
        matched = true
        break
    end
end
if not matched then
    return 0
end
redis.call('SET', KEYS[1], ARGV[1], 'EX', ARGV[2])
return 1
"""


class WorkflowStorageError(RuntimeError):
    """高风险工作流 Checkpoint 或幂等存储读写失败时抛出，驱动上层 Fail-Closed 阻断。"""


def _resolve_backend(explicit_backend: str | None) -> str:
    backend = (
        explicit_backend
        or os.getenv("AGENT_WORKFLOW_STORAGE_BACKEND")
        or os.getenv("AGENT_WORKFLOW_CHECKPOINT_BACKEND")
        or os.getenv("AGENT_SESSION_MEMORY_BACKEND")
        or "redis"
    ).strip().lower()
    if backend in {"memory", "in_memory", "inmemory", "offline"}:
        return "memory"
    if backend == "redis":
        return "redis"
    raise ValueError("工作流存储 backend 只支持 redis 或 memory")


def _resolve_ttl(default_seconds: int = 86400) -> int:
    raw = (os.getenv("AGENT_WORKFLOW_TTL_SECONDS") or str(default_seconds)).strip()
    try:
        ttl = int(raw)
    except ValueError as exc:
        raise ValueError("AGENT_WORKFLOW_TTL_SECONDS 必须是正整数") from exc
    if ttl < 1:
        raise ValueError("AGENT_WORKFLOW_TTL_SECONDS 必须是正整数")
    return ttl


class WorkflowCheckpointStorage(MutableMapping[tuple[str, str], dict[str, Any]]):
    """按 `(session_id, workflow_id)` 持久化暂停中的 HITL 审批上下文与冻结业务事实。

    课程说明：在线 `/chat` 与 `/chat/resume` 热路径仅调用单键 `save` / `load` / `compare_and_save`；
    `MutableMapping` 接口（如 `clear()` / 下标读取）仅供课程离线回归断言与环境清理使用，生产热路径禁止触发 `SCAN`。
    """

    def __init__(
        self,
        lesson: int,
        *,
        backend: str | None = None,
        redis_client: Any | None = None,
        ttl_seconds: int | None = None,
    ) -> None:
        self.lesson = lesson
        self._explicit_backend = backend
        self._explicit_redis = redis_client
        self._explicit_ttl = ttl_seconds
        self._local: dict[tuple[str, str], dict[str, Any]] = {}
        self._lock = Lock()
        self._cached_url: str | None = None
        self._cached_redis: Any | None = None

    @property
    def backend(self) -> str:
        return _resolve_backend(self._explicit_backend)

    @property
    def ttl(self) -> int:
        return self._explicit_ttl if self._explicit_ttl is not None else _resolve_ttl()

    @property
    def prefix(self) -> str:
        namespace = (os.getenv("AGENT_SESSION_MEMORY_NAMESPACE") or "course").strip()
        return f"{namespace}:lesson-{self.lesson:02d}:checkpoint"

    def _redis(self) -> Any | None:
        if self.backend != "redis":
            return None
        if self._explicit_redis is not None:
            return self._explicit_redis
        url = (os.getenv("AGENT_SESSION_REDIS_URL") or "redis://127.0.0.1:6379/0").strip()
        with self._lock:
            if self._cached_redis is None or self._cached_url != url:
                self._cached_url = url
                self._cached_redis = Redis.from_url(
                    url,
                    decode_responses=True,
                    socket_connect_timeout=1,
                    socket_timeout=1,
                    retry=Retry(NoBackoff(), 0),
                )
            return self._cached_redis

    def key(self, session_id: str, workflow_id: str) -> str:
        return f"{self.prefix}:{quote(session_id, safe='')}:{quote(workflow_id, safe='')}"

    def _parse_key(self, raw_key: str) -> tuple[str, str]:
        tail = raw_key[len(self.prefix) + 1 :]
        encoded_session, encoded_workflow = tail.split(":", 1)
        return unquote(encoded_session), unquote(encoded_workflow)

    def save(self, session_id: str, workflow_id: str, checkpoint: dict[str, Any]) -> None:
        """写入或更新审批 Checkpoint；Redis 故障时抛 `WorkflowStorageError` 阻断假暂停。"""
        client = self._redis()
        if client is None:
            with self._lock:
                self._local[(session_id, workflow_id)] = checkpoint
            return
        try:
            raw = json.dumps(checkpoint, ensure_ascii=False)
            client.set(self.key(session_id, workflow_id), raw, ex=self.ttl)
        except (RedisError, TypeError, ValueError) as exc:
            raise WorkflowStorageError("checkpoint_store_unavailable") from exc

    def load(self, session_id: str, workflow_id: str) -> dict[str, Any] | None:
        """读取暂停的审批 Checkpoint；Redis 故障时抛 `WorkflowStorageError` 阻断恢复。"""
        client = self._redis()
        if client is None:
            with self._lock:
                return self._local.get((session_id, workflow_id))
        try:
            raw = client.get(self.key(session_id, workflow_id))
            if raw is None:
                return None
            payload = json.loads(raw)
        except (RedisError, json.JSONDecodeError) as exc:
            raise WorkflowStorageError("checkpoint_store_unavailable") from exc
        return payload if isinstance(payload, dict) else None

    def compare_and_save(
        self,
        session_id: str,
        workflow_id: str,
        checkpoint: dict[str, Any],
        *,
        allowed_statuses: tuple[str, ...] = ("paused",),
    ) -> bool:
        """仅当现有 Checkpoint 的 `workflow.status` 属于 `allowed_statuses` 时才原子推进到新状态。"""
        client = self._redis()
        if client is None:
            with self._lock:
                existing = self._local.get((session_id, workflow_id))
                if not isinstance(existing, dict):
                    return False
                current_wf = existing.get("workflow")
                current_status = current_wf.get("status") if isinstance(current_wf, dict) else None
                if current_status not in allowed_statuses:
                    return False
                self._local[(session_id, workflow_id)] = checkpoint
                return True
        try:
            raw = json.dumps(checkpoint, ensure_ascii=False)
            allowed_json = json.dumps(list(allowed_statuses), ensure_ascii=False)
            updated = client.eval(
                _COMPARE_AND_SAVE_CHECKPOINT,
                1,
                self.key(session_id, workflow_id),
                raw,
                self.ttl,
                allowed_json,
            )
        except (RedisError, TypeError, ValueError) as exc:
            raise WorkflowStorageError("checkpoint_store_unavailable") from exc
        return bool(int(updated))

    def __getitem__(self, item: tuple[str, str]) -> dict[str, Any]:
        found = self.load(item[0], item[1])
        if found is None:
            raise KeyError(item)
        return found

    def __setitem__(self, item: tuple[str, str], value: dict[str, Any]) -> None:
        self.save(item[0], item[1], value)

    def __delitem__(self, item: tuple[str, str]) -> None:
        client = self._redis()
        if client is None:
            with self._lock:
                del self._local[item]
            return
        try:
            deleted = client.delete(self.key(item[0], item[1]))
        except RedisError as exc:
            raise WorkflowStorageError("checkpoint_store_unavailable") from exc
        if not deleted:
            raise KeyError(item)

    def __iter__(self) -> Iterator[tuple[str, str]]:
        client = self._redis()
        if client is None:
            with self._lock:
                keys = list(self._local.keys())
            return iter(keys)
        try:
            matched = [self._parse_key(str(k)) for k in client.scan_iter(match=f"{self.prefix}:*")]
        except RedisError as exc:
            raise WorkflowStorageError("checkpoint_store_unavailable") from exc
        return iter(matched)

    def __len__(self) -> int:
        client = self._redis()
        if client is None:
            with self._lock:
                return len(self._local)
        return sum(1 for _ in self)

    def clear(self) -> None:
        client = self._redis()
        if client is None:
            with self._lock:
                self._local.clear()
            return
        try:
            keys = list(client.scan_iter(match=f"{self.prefix}:*"))
            if keys:
                client.delete(*keys)
        except RedisError as exc:
            raise WorkflowStorageError("checkpoint_store_unavailable") from exc


class IdempotencyStorage(MutableMapping[str, dict[str, Any]]):
    """按 `idempotency_key` 跨实例防止同一审批恢复动作重复提交。"""

    def __init__(
        self,
        lesson: int,
        *,
        backend: str | None = None,
        redis_client: Any | None = None,
        ttl_seconds: int | None = None,
    ) -> None:
        self.lesson = lesson
        self._explicit_backend = backend
        self._explicit_redis = redis_client
        self._explicit_ttl = ttl_seconds
        self._local: dict[str, dict[str, Any]] = {}
        self._lock = Lock()
        self._cached_url: str | None = None
        self._cached_redis: Any | None = None

    @property
    def backend(self) -> str:
        return _resolve_backend(self._explicit_backend)

    @property
    def ttl(self) -> int:
        return self._explicit_ttl if self._explicit_ttl is not None else _resolve_ttl()

    @property
    def prefix(self) -> str:
        namespace = (os.getenv("AGENT_SESSION_MEMORY_NAMESPACE") or "course").strip()
        return f"{namespace}:lesson-{self.lesson:02d}:idempotency"

    def _redis(self) -> Any | None:
        if self.backend != "redis":
            return None
        if self._explicit_redis is not None:
            return self._explicit_redis
        url = (os.getenv("AGENT_SESSION_REDIS_URL") or "redis://127.0.0.1:6379/0").strip()
        with self._lock:
            if self._cached_redis is None or self._cached_url != url:
                self._cached_url = url
                self._cached_redis = Redis.from_url(
                    url,
                    decode_responses=True,
                    socket_connect_timeout=1,
                    socket_timeout=1,
                    retry=Retry(NoBackoff(), 0),
                )
            return self._cached_redis

    def key(self, idempotency_key: str) -> str:
        return f"{self.prefix}:{quote(idempotency_key, safe='')}"

    def _parse_key(self, raw_key: str) -> str:
        return unquote(raw_key[len(self.prefix) + 1 :])

    def is_claimed(self, idempotency_key: str) -> bool:
        """只读检查幂等键是否已被消费（用于 `rejected` / `need_more_info` 分支及跨会话重放预检）。"""
        client = self._redis()
        if client is None:
            with self._lock:
                return idempotency_key in self._local
        try:
            return client.get(self.key(idempotency_key)) is not None
        except RedisError as exc:
            raise WorkflowStorageError("idempotency_store_unavailable") from exc

    def claim_once(self, idempotency_key: str, payload: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        """原子占坑或返回历史提交结果：`Returns (idempotent_replay, stored_payload)`。"""
        client = self._redis()
        if client is None:
            with self._lock:
                if idempotency_key in self._local:
                    return True, dict(self._local[idempotency_key])
                self._local[idempotency_key] = dict(payload)
                return False, dict(payload)
        try:
            raw_payload = json.dumps(payload, ensure_ascii=False)
            replay_flag, stored_raw = client.eval(
                _CLAIM_IDEMPOTENCY,
                1,
                self.key(idempotency_key),
                raw_payload,
                self.ttl,
            )
            stored = json.loads(stored_raw)
        except (RedisError, TypeError, ValueError) as exc:
            raise WorkflowStorageError("idempotency_store_unavailable") from exc
        return bool(int(replay_flag)), stored if isinstance(stored, dict) else dict(payload)

    def __getitem__(self, idempotency_key: str) -> dict[str, Any]:
        client = self._redis()
        if client is None:
            with self._lock:
                return self._local[idempotency_key]
        try:
            raw = client.get(self.key(idempotency_key))
            if raw is None:
                raise KeyError(idempotency_key)
            loaded = json.loads(raw)
        except (RedisError, json.JSONDecodeError) as exc:
            raise WorkflowStorageError("idempotency_store_unavailable") from exc
        if not isinstance(loaded, dict):
            raise KeyError(idempotency_key)
        return loaded

    def __setitem__(self, idempotency_key: str, value: dict[str, Any]) -> None:
        client = self._redis()
        if client is None:
            with self._lock:
                self._local[idempotency_key] = value
            return
        try:
            client.set(self.key(idempotency_key), json.dumps(value, ensure_ascii=False), ex=self.ttl)
        except (RedisError, TypeError, ValueError) as exc:
            raise WorkflowStorageError("idempotency_store_unavailable") from exc

    def __delitem__(self, idempotency_key: str) -> None:
        client = self._redis()
        if client is None:
            with self._lock:
                del self._local[idempotency_key]
            return
        try:
            deleted = client.delete(self.key(idempotency_key))
        except RedisError as exc:
            raise WorkflowStorageError("idempotency_store_unavailable") from exc
        if not deleted:
            raise KeyError(idempotency_key)

    def __iter__(self) -> Iterator[str]:
        client = self._redis()
        if client is None:
            with self._lock:
                keys = list(self._local.keys())
            return iter(keys)
        try:
            matched = [self._parse_key(str(k)) for k in client.scan_iter(match=f"{self.prefix}:*")]
        except RedisError as exc:
            raise WorkflowStorageError("idempotency_store_unavailable") from exc
        return iter(matched)

    def __len__(self) -> int:
        client = self._redis()
        if client is None:
            with self._lock:
                return len(self._local)
        return sum(1 for _ in self)

    def clear(self) -> None:
        client = self._redis()
        if client is None:
            with self._lock:
                self._local.clear()
            return
        try:
            keys = list(client.scan_iter(match=f"{self.prefix}:*"))
            if keys:
                client.delete(*keys)
        except RedisError as exc:
            raise WorkflowStorageError("idempotency_store_unavailable") from exc
