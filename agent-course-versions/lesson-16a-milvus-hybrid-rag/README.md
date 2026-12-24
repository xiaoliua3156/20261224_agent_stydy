# 第 16a 课代码：用 Milvus 做原生混合检索

大促压测启动了多个客服后端。第 16 课的每个进程各建一份本地向量和倒排表；这一课把同一份 `knowledge_chunks.json`（含售后、促销、商品、物流运费、发票与分期支付共 16 条规则切片）同步到 Milvus 3.0 Standalone。多个实例使用同一模型和同一集合；每个实例继续在内存中缓存本版本的稳定知识命中。

## 启动

在代码仓根目录准备好 `agent-course-versions/course.env` 中的 `AGENT_OPENAI_API_KEY` 和 `AGENT_EMBEDDING_MODEL`，用安装了课程依赖（含 `pymilvus==3.0.1`）的 Python 运行：

```bash
docker compose -f docker-compose.infra.yml up -d milvus-standalone
cd agent-course-versions/lesson-16a-milvus-hybrid-rag/backend
python main.py
```

首次知识请求会连接 `AGENT_MILVUS_URI`（默认 `http://127.0.0.1:19530`）。配置鉴权、数据库或读取一致性时，可设置 `AGENT_MILVUS_TOKEN`、`AGENT_MILVUS_DB_NAME`、`AGENT_MILVUS_CONSISTENCY_LEVEL`（默认 `Strong`，高并发可切为 `Bounded`）。集合名形如 `xiaozhe_lesson16a_kb_2560d_<hash>`，维度取自模型实际输出，后缀由嵌入服务地址、模型名和代码中显式维护的 `SCHEMA_VERSION` 共同决定。

## 用聊天入口看三种结果

| 在调试后台提问 | 查看响应里的 `session_state.rag` |
| --- | --- |
| 耳机赠品少了，包装盒也压坏了，还能处理售后吗？ | `plan.allowed_topics` 为售后。对照 `vector_chunk_ids`、`keyword_chunk_ids` 和最终引用，查看两路各自召回了哪些片段。 |
| 连续两次问“电子发票通常多久能准备好？” | 两次 `index.version` 相同。首次检索通过证据门后，第二次 `cache.cache_hit` 为 `true`；引用仍来自发票规则。 |
| 我的订单物流到哪了？ | `realtime_gap=true`，索引为空，两路命中为空。第 17 课接入实时业务事实。 |

## 跟着一次请求读代码

1. `backend/agents/customer_service_agent.py` 复用第 16 课的聊天入口。它先识别实时问题，稳定知识请求才会进入索引和检索缓存。
2. `backend/rag/index_cache.py` 读取课内语料，把正文和元数据一起计入哈希。`backend/rag/milvus_store.py` 对照集合中的 `chunk_id` 和 `content_hash`，为新增、修改的片段生成向量，删除源文件已移除的片段。同步状态 `created`、`incremental`、`reused` 分别代表首次建集合、有差异和无差异。
3. `backend/rag/hybrid_retrieval.py` 把发布状态和计划允许的主题同时传入 COSINE 和中文 BM25 检索。每路最多取 4 条，Milvus 按 0.65 和 0.35 的权重融合，最多保留两路合计的 8 条候选。证据门用归一化后的原问检查候选：需命中高区分度标注词（排除仅命中单个“耳机”“售后”等宽泛大类词）、同时命中两个及以上业务词，或在剥离常见口水虚词后与标题、正文共享至少三个连续实质字符。有实质词面依据时，余弦分与校准后的 BM25 分取较高者，达到 0.34 即可参与最终排序；无实质词面依据的纯语义改述需要余弦分达到 0.55。你可以在 `source_scores` 中对照 `text_match`、绝对证据分 `calibrated` 和门槛 `threshold`。通过后按 75% 的证据分和 25% 的融合分计算 `final`，最低保留过门阈值。
4. 回答引用通过证据门的片段。缓存键包含索引版本和检索计划，缓存里保存的是命中片段；生成的最终话术和用户运行上下文留在本轮请求中。

在一台实例上更新 `backend/knowledge_chunks.json` 后，执行 `curl -X POST http://127.0.0.1:8000/knowledge/reload`（本地双实例联调可分别以 `PORT=8000 python main.py` 和 `PORT=8001 python main.py` 启动）。响应中的 `index.version` 和 `sync_mode` 可用来核对同步结果。该实例会清空检索缓存，并在旧索引上的在途查询归零后关闭旧连接。使用同一集合的其他实例下次查询时会读取片段主键与哈希，核对缓存版本，再直接引用 Milvus 当前的正文和元数据。注意本课由服务实例兼任同步入口（冷启动首次知识请求和 `reload` 都会将本机文件同步到共享集合），因此多实例滚动更新前应先将新版文件分发到所有实例；真实生产环境应拆为独立发布任务写库、在线服务实例只读加载。

离线演练时设置 `AGENT_COURSE_OFFLINE_RAG=1` 或 `AGENT_VECTOR_BACKEND=memory`，然后照常启动后端。此时 `vector_backend=offline_memory`，双字特征与术语匹配提供可重复的测试结果，聊天响应同时给出引用；在线模式的 `vector_backend=milvus` 才表示使用了服务端中文 BM25。
