"""第 16a 课的 Milvus 集合、增量同步和双路召回。"""

import hashlib
import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from api.schemas import KnowledgeChunk
from pymilvus import (
    AnnSearchRequest,
    DataType,
    Function,
    FunctionType,
    MilvusClient,
    WeightedRanker,
)
from pymilvus.client.search_result import Hit
from pymilvus.exceptions import MilvusException

SCHEMA_VERSION = "v3_entity"
PRIMARY_KEY_MAX_BYTES = 512
SHORT_SCALAR_MAX_BYTES = 128
METADATA_SCALAR_MAX_BYTES = 1024
KEYWORDS_JSON_MAX_BYTES = 2048
CONTENT_MAX_BYTES = 8192
SEARCH_TEXT_MAX_BYTES = 16384

FIELD_MAX_BYTES: dict[str, int] = {
    "chunk_id": PRIMARY_KEY_MAX_BYTES,
    "topic": SHORT_SCALAR_MAX_BYTES,
    "status": SHORT_SCALAR_MAX_BYTES,
    "version": SHORT_SCALAR_MAX_BYTES,
    "content_hash": SHORT_SCALAR_MAX_BYTES,
    "title": METADATA_SCALAR_MAX_BYTES,
    "section": METADATA_SCALAR_MAX_BYTES,
    "source": METADATA_SCALAR_MAX_BYTES,
    "keywords_json": KEYWORDS_JSON_MAX_BYTES,
    "content": CONTENT_MAX_BYTES,
    "search_text": SEARCH_TEXT_MAX_BYTES,
}

OUTPUT_CHUNK_FIELDS = (
    "chunk_id",
    "topic",
    "status",
    "title",
    "section",
    "version",
    "source",
    "content",
    "keywords_json",
    "content_hash",
)


@dataclass(frozen=True)
class MilvusDualSearchResult:
    fused_scores: dict[str, float]
    dense_scores: dict[str, float]
    bm25_scores: dict[str, float]
    chunks_by_id: dict[str, KnowledgeChunk]


def chunk_from_hit(hit: Hit) -> KnowledgeChunk:
    entity = hit["entity"]
    return KnowledgeChunk(
        chunk_id=hit["chunk_id"],
        topic=entity["topic"],
        status=entity["status"],
        title=entity["title"],
        section=entity["section"],
        version=entity["version"],
        source_path=entity["source"],
        text=entity["content"],
        keywords=json.loads(entity["keywords_json"]),
    )


def content_hash(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(payload).hexdigest()


def validate_rows_utf8_bytes(rows: list[dict[str, str]]) -> None:
    """在调用远端 Embedding 前校验各标量列的 UTF-8 字节长度，防止超长中文写入失败浪费向量化额度。"""
    for row in rows:
        chunk_id = row.get("chunk_id", "<unknown>")
        for field_name, max_bytes in FIELD_MAX_BYTES.items():
            raw_val = row.get(field_name, "")
            actual_bytes = len(raw_val.encode("utf-8"))
            if actual_bytes > max_bytes:
                raise ValueError(
                    f"知识片段 {chunk_id} 的字段 {field_name} UTF-8 字节数为 {actual_bytes}，"
                    f"超出 Milvus VARCHAR 上限 {max_bytes}"
                )


class MilvusStore:
    def __init__(
        self,
        model_identity: list[str | None],
        dimension: int,
        timeout: float = 15.0,
        sync_timeout: float = 45.0,
    ) -> None:
        self.dimension = dimension
        self.timeout = timeout
        # 本地容器首次 flush + 建索引 + load 耗时约 10~15s，同步预算独立放宽，避免误伤慢磁盘环境。
        self.sync_timeout = max(timeout, sync_timeout)
        # Schema 字段、分词器或字节上限变更时需手动递增 SCHEMA_VERSION，配合模型身份与实测维度隔离物理集合。
        fingerprint = content_hash([SCHEMA_VERSION, model_identity])[:12]
        self.name = f"xiaozhe_lesson16a_kb_{dimension}d_{fingerprint}"
        try:
            self.client = MilvusClient(
                uri=os.getenv("AGENT_MILVUS_URI", "http://127.0.0.1:19530"),
                token=os.getenv("AGENT_MILVUS_TOKEN", ""),
                db_name=os.getenv("AGENT_MILVUS_DB_NAME", "default"),
                timeout=timeout,
            )
        except (MilvusException, OSError) as exc:
            raise RuntimeError(
                "无法连接 Milvus，请启动 milvus-standalone 并核对连接配置，"
                "或设置 AGENT_COURSE_OFFLINE_RAG=1 进行离线演练。"
            ) from exc

    @staticmethod
    def _consistency_level() -> str:
        return os.getenv("AGENT_MILVUS_CONSISTENCY_LEVEL", "Strong")

    def close(self) -> None:
        self.client.close()

    def create_collection(self) -> None:
        schema = self.client.create_schema(auto_id=False, enable_dynamic_field=False)
        # Milvus VARCHAR 的 max_length 单位是 UTF-8 字节，按枚举/哈希、引用元数据、正文与分词输入分层设定。
        schema.add_field("chunk_id", DataType.VARCHAR, max_length=PRIMARY_KEY_MAX_BYTES, is_primary=True)
        for field in ("topic", "status", "version", "content_hash"):
            schema.add_field(field, DataType.VARCHAR, max_length=SHORT_SCALAR_MAX_BYTES)
        for field in ("title", "section", "source"):
            schema.add_field(field, DataType.VARCHAR, max_length=METADATA_SCALAR_MAX_BYTES)
        schema.add_field("content", DataType.VARCHAR, max_length=CONTENT_MAX_BYTES)
        schema.add_field("keywords_json", DataType.VARCHAR, max_length=KEYWORDS_JSON_MAX_BYTES)
        schema.add_field(
            "search_text",
            DataType.VARCHAR,
            max_length=SEARCH_TEXT_MAX_BYTES,
            enable_analyzer=True,
            analyzer_params={"type": "chinese"},
        )
        schema.add_field("dense_vector", DataType.FLOAT_VECTOR, dim=self.dimension)
        schema.add_field("sparse_vector", DataType.SPARSE_FLOAT_VECTOR)
        schema.add_function(
            Function("chinese_bm25", FunctionType.BM25, ["search_text"], ["sparse_vector"])
        )

        indexes = self.client.prepare_index_params()
        indexes.add_index("dense_vector", index_type="AUTOINDEX", metric_type="COSINE")
        indexes.add_index("sparse_vector", index_type="SPARSE_INVERTED_INDEX", metric_type="BM25")
        indexes.add_index("topic", index_type="INVERTED")
        indexes.add_index("status", index_type="INVERTED")
        self.client.create_collection(
            self.name,
            schema=schema,
            index_params=indexes,
            consistency_level=self._consistency_level(),
            timeout=self.sync_timeout,
        )

    def stored_hashes(self) -> dict[str, str]:
        """仅读取主键和修订哈希，供增量同步和本课小语料的版本校验共用。"""
        previous: dict[str, str] = {}
        offset = 0
        expr = 'chunk_id != ""'
        consistency = self._consistency_level()
        while True:
            page = self.client.query(
                self.name,
                filter=expr,
                order_by=["chunk_id:asc"],
                output_fields=["chunk_id", "content_hash"],
                limit=1000,
                offset=offset,
                consistency_level=consistency,
                timeout=self.timeout,
            )
            previous.update({row["chunk_id"]: row["content_hash"] for row in page})
            if len(page) < 1000:
                return previous
            offset += len(page)
            # 单次请求的 offset + limit 最多 16,384。按主键排序，可从上一窗口的末行继续。
            if offset + 1000 > 16_384:
                expr = "chunk_id > " + json.dumps(page[-1]["chunk_id"], ensure_ascii=False)
                offset = 0

    def _wait_for_indexes(self) -> None:
        deadline = time.monotonic() + self.sync_timeout
        for name in ("dense_vector", "sparse_vector"):
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"等待 Milvus 索引 {name} 就绪超时")
                info = self.client.describe_index(self.name, index_name=name, timeout=remaining)
                state = (info or {}).get("state")
                # 小语料未达段建索引行数阈值时，Milvus 返回 IndexStateNone 且 pending_index_rows == 0，此时已可直接暴力精确检索。
                if state == "Finished" or (
                    state == "IndexStateNone" and (info or {}).get("pending_index_rows") == 0
                ):
                    break
                if state == "Failed":
                    raise RuntimeError(f"Milvus 索引 {name} 构建失败")
                time.sleep(min(0.1, remaining))

    def sync(
        self,
        rows: list[dict[str, str]],
        embed_documents: Callable[[list[str]], list[list[float]]],
    ) -> str:
        validate_rows_utf8_bytes(rows)
        created = not self.client.has_collection(self.name, timeout=self.timeout)
        if created:
            try:
                self.create_collection()
            except MilvusException:
                # 多实例同时冷启动抢建同一集合时，先等兄弟实例建完索引，再执行 load_collection 复用。
                if not self.client.has_collection(self.name, timeout=self.timeout):
                    raise
                created = False
                self._wait_for_indexes()
                self.client.load_collection(self.name, timeout=self.sync_timeout)
        else:
            self._wait_for_indexes()
            self.client.load_collection(self.name, timeout=self.sync_timeout)
        previous = self.stored_hashes()
        changed = [row for row in rows if previous.get(row["chunk_id"]) != row["content_hash"]]
        removed = set(previous) - {row["chunk_id"] for row in rows}
        if changed:
            vectors = embed_documents([row["search_text"] for row in changed])
            self.client.upsert(
                self.name,
                data=[
                    {**row, "dense_vector": vector}
                    for row, vector in zip(changed, vectors, strict=True)
                ],
                timeout=self.sync_timeout,
            )
        if removed:
            self.client.delete(self.name, ids=sorted(removed), timeout=self.sync_timeout)
        if changed or removed:
            self.client.flush(self.name, timeout=self.sync_timeout)
            # 等待刷新后的数据加载完毕，再让本地检索缓存切换版本。
            self.client.refresh_load(self.name, timeout=self.sync_timeout)
        self._wait_for_indexes()
        if created:
            return "created"
        return "incremental" if changed or removed else "reused"

    def search(
        self,
        query: str,
        vector: list[float],
        expr: str,
        limit: int,
        *,
        include_channel_breakdown: bool = True,
    ) -> MilvusDualSearchResult:
        consistency = self._consistency_level()
        channels = (
            ("dense_vector", "COSINE", [vector]),
            ("sparse_vector", "BM25", [query]),
        )
        requests = [
            AnnSearchRequest(data, field, {"metric_type": metric}, limit, expr=expr)
            for field, metric, data in channels
        ]
        # 课程重点：两路各取前 K，服务端按度量归一化后加权，对最多 2K 个候选统一排序。
        # 即使问题无关也会有第一名，融合名次本身不能证明某条规则足以回答用户。
        fused = self.client.hybrid_search(
            self.name,
            reqs=requests,
            ranker=WeightedRanker(0.65, 0.35, norm_score=True),
            limit=2 * limit,
            output_fields=list(OUTPUT_CHUNK_FIELDS),
            consistency_level=consistency,
            timeout=self.timeout,
        )[0]
        chunks = {hit["chunk_id"]: chunk_from_hit(hit) for hit in fused}
        fused_scores = {hit["chunk_id"]: float(hit["distance"]) for hit in fused}
        revisions = {hit["chunk_id"]: hit["entity"]["content_hash"] for hit in fused}

        # 单路分用于证据门：有词面依据时门槛为 0.34，纯语义改述需 COSINE 达到 0.55。
        # TracePanel 也用单路查询展示各自命中的片段；单路按 2 * limit 取回以覆盖全部融合候选。
        # 同一轮检索拆成三次请求期间若恰逢其他实例更新，仅采纳与融合命中同一修订哈希的单路分数。
        def channel_scores(field: str, metric: str, data: list[Any]) -> dict[str, float]:
            hits = self.client.search(
                self.name,
                data=data,
                anns_field=field,
                search_params={"metric_type": metric},
                filter=expr,
                limit=2 * limit,
                output_fields=list(OUTPUT_CHUNK_FIELDS),
                consistency_level=consistency,
                timeout=self.timeout,
            )[0]
            return {
                hit["chunk_id"]: float(hit["distance"])
                for hit in hits
                if hit["entity"]["content_hash"] == revisions.get(hit["chunk_id"])
            }

        dense = channel_scores(*channels[0]) if include_channel_breakdown else {}
        bm25 = channel_scores(*channels[1]) if include_channel_breakdown else {}
        return MilvusDualSearchResult(fused_scores, dense, bm25, chunks)
