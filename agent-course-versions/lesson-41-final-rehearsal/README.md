# 第 41 课代码：大促前夜总演习

这一版是第十幕的阶段性最终 Agent。它沿用第九幕后的 Trace、Evaluation、失败归因和成本治理能力，并把前面课程已经出现过的 Tool、RAG、Workflow/HITL、Resume、降级和安全拒绝放到同一个大促验证入口里。

## 模块划分

- `api/`：聊天、恢复、知识热刷新（`POST /knowledge/reload`）、Trace、Eval 和 Feedback 路由；路由只负责接入，不写业务分支。
- `agents/`：第 41 课综合演练 Agent 编排层，串联 Tool、RAG、Workflow/HITL、降级、安全和成本治理。
- `models/router_client.py`：真实大模型路由层；配置 `AGENT_OPENAI_API_KEY` 后，由模型生成结构化 RoutePlan 候选，再交给服务端策略收敛。
- `models/answer_client.py`：真实大模型回答层；只基于 Tool Observation、RAG citations、Workflow 状态等受控事实生成最终客服话术。
- `tools/`、`integrations/`：订单详情、物流查询和小哲电商业务后端集成；实时事实由 Tool 和业务后端提供，不由模型推测。
- `rag/` 读取 `knowledge/` 下的 13 份已发布 Markdown 知识文件，按 `knowledge_domain` 前置过滤检索并产出可核对的引用。`milvus_store.py` 管理共享 Milvus 3.0 集合（显式 Schema + 中文 BM25 `Function` + 幂等增量同步）和双路召回，`hybrid_retrieval.py` 完成按规则去重、`Qwen3-Reranker-8B` 指令感知精排（含降级词面证据门校准）与检索缓存。
- `workflows/`：HITL checkpoint、恢复令牌、冻结字段复核和幂等提交。
- `observability/`、`evals/`、`feedback/`、`cost/`：公开 Trace、回归评测、反馈归因和请求级成本治理。
- `state/`、`config/`：反馈、审批和公共缓存的课程状态，以及共享运行配置。
- `context/builder.py` 按受理轮次检查 Redis 快照中的待澄清任务。用户可在随后两轮补齐所缺字段，成功领取的补参请求才会沿用原意图。

## 核心链路

```text
/chat
  -> classify_intent(user_message) 作为回退
  -> route_model_client.plan_route_candidate(...) 生成结构化 RoutePlan 候选
  -> Pydantic 严格校验 + Tool/知识域白名单 + 风险与 Workflow 边界收敛
  -> runtime_context_built / context_built
  -> Tool path / RAG path / Workflow-HITL path / degradation path / security path
  -> answer_model_client.compose_answer(...) 用受控事实生成最终客服话术
  -> build_cost_summary(...)
  -> trace_store.add(cost_recorded)
  -> ChatResponse(tool_calls, citations, session_state.workflow, session_state.trace, session_state.cost_summary)

/chat/resume
  -> 校验 workflow_id + resume_token
  -> 复核冻结业务事实
  -> 记录人工审批结果
  -> 返回 ChatResumeResponse

/eval/run
  -> 运行 cases.yml 中的大促回归场景
```

## 本课专属验证

- 物流查询：`SO20260602103000009-a1000009` 必须走 `get_order_detail` 和 `get_order_logistics`。
- 活动/会员规则：618 满减和金卡会员券必须走 RAG + reranker，并返回 `promotion_618_stack_rule`、`member_coupon_gold_rule` 引用，同时在 `session_state.rag` 和公开 trace 里记录重排信号。
- 大模型接入：配置真实 `AGENT_OPENAI_API_KEY` 时，路由模型会输出 8 字段结构化候选，并记录 `candidate_validated`、`candidate_applied` 和最终 `policy_constraints`；未配置或候选无效时保留课程可运行回退。
- 未发货退款：`SO20260601090000008-a1000008` 必须进入 workflow，停在 `require_approval`，并返回 `resume_token`。
- 审批恢复：`/chat/resume` 校验 checkpoint、恢复令牌和冻结字段，重复审批保持幂等。
- 综合兜底：服务超时走降级转人工，低置信活动规则不编造，安全请求不泄露受保护内容。

## 截图对照

未发货退款路径会停在 `require_approval`，并把 `resume_token`、`langgraph_after_sale_workflow` 和请求级成本摘要放在观察台里：

![第 41 课 HITL 与成本摘要](./screenshots/hitl-cost-boundary.png)

`/eval/run` 会同时检查答案、Tool、RAG citation、Trace、session_state 和 HITL 恢复边界。本次总演习 15 个 case 全部通过：原有 9 条大促主线保持不变，新增 6 条用于防止否定退款误路由、商品联合回答、退款进度、已发货退款、签收后退货和 FAQ 知识选择能力倒退。

![第 41 课 Evaluation 汇总](./screenshots/eval-summary.png)

评测维度里重点看失败数是否为 0，以及物流、RAG、售后审批、恢复令牌、幂等恢复、降级和安全注入这些核心场景是否被覆盖：

![第 41 课 Evaluation 维度与覆盖](./screenshots/eval-dimensions.png)

## 当前边界

- 这是课程级最终演练快照，不是完整生产 FinOps、工单系统、客服质检平台或线上监控平台。
- 最终版支持真实大模型调用；没有配置模型 Key 时，非 RAG 路径会用规则路由和确定性话术兜底。RAG 路径不会静默伪造语义检索，离线课堂或测试需明确开启下一条所述开关。
- RAG 首次知识请求连接 Milvus 3.0 Standalone（`AGENT_MILVUS_URI`，默认 `http://127.0.0.1:19530`），使用 `AGENT_EMBEDDING_MODEL`（默认 `Qwen/Qwen3-Embedding-4B`）的稠密向量和原生中文 BM25，按 `knowledge_domain` 标量 `INVERTED` 索引前置过滤。`session_state.rag` 中的 `vector_policy_ids` 与 `keyword_policy_ids` 分别展示两路单独召回的政策。
- 打开 `AGENT_RAG_RERANK_ENABLED=true` 并提供模型 Key（`AGENT_RAG_RERANK_API_KEY` 或复用 `AGENT_OPENAI_API_KEY`）时，在线候选经 Cross-Encoder `Qwen/Qwen3-Reranker-8B`（带相关性约束 `instruction`）精排，`rerank_mode=commercial_reranker`、`rerank_degraded=false`；精排请求超时或异常时会显式打印 `RAG_RERANK_DEGRADED` 告警、在 `session_state.rag` 与公开 trace 中标记 `rerank_degraded=true`（且不缓存降级结果），并自动降级到 `lesson41_lightweight`（核对去噪实质词面与 `0.55` 纯语义门槛，防止弱余弦超纲候选穿透 `0.34` 证据门）。若 Milvus 或 Embedding 服务运行时不可达，则会记录 `RAG_BACKEND_DEGRADED` 并安全降级至 `transfer_to_human`。设置 `AGENT_COURSE_OFFLINE_RAG=1` 或 `AGENT_VECTOR_BACKEND=memory` 可用本地字符向量做离线回归。
- 修改 `backend/knowledge/*.md` 后，可对运行中的实例直接执行 `curl -X POST http://127.0.0.1:8000/knowledge/reload`（或重启实例触发首次检索），即可把变更增量同步到共享的 `xiaozhe_lesson41_kb_…` 集合，并清理本机引用、索引、检索及公共 FAQ 缓存。注意课程演示由各服务实例兼任同步写入方，多实例更新前应先同步知识文件版本；真实生产环境应拆为独立发布任务写库、在线客服实例只读加载。
- 商品、订单和售后状态默认来自电商业务后端；Tool 参数中的 `fact_source=business_api` 可证明在线事实来源。只有独立设置 `AGENT_COURSE_OFFLINE_FACTS=1` 时，才允许使用与业务种子完全一致的 `course_seed_mirror`。`AGENT_COURSE_DISABLE_LLM=1` 只禁用模型，不会授权业务镜像，因此在线接口失败不会被镜像数据静默掩盖。
- 普通商品、订单、FAQ 和活动由模型候选参与规划；退款、退货、安全和故障降级仍经过确定性规则守卫，因为这些规则承担权限、安全和业务状态机边界，而不是替代普通自然语言理解。
- FAQ 使用用户原始问题执行 Hybrid RAG，再由知识域、排序分数和证据阈值选择 Citation；公共缓存按索引版本与 `policy_id` 隔离，只保存知识答案，不保存带用户身份的模型最终话术。
- 高风险退款只记录模拟审批结果，不执行真实资金退款。
- 第 46 课不继续新增主线 Agent 能力，只整理高级增强方向和项目表达。

## 启动后端（含 Milvus 3.0、Redis 与电商后端完整部署）

在代码仓根目录准备好 `agent-course-versions/course.env`（填好 `AGENT_OPENAI_API_KEY`，默认已启用 `AGENT_VECTOR_BACKEND=milvus`、`AGENT_EMBEDDING_MODEL=Qwen/Qwen3-Embedding-4B`、`AGENT_RAG_RERANK_ENABLED=true` 与 `AGENT_RAG_RERANK_MODEL=Qwen/Qwen3-Reranker-8B`），一次性拉起 MySQL、电商业务后端、Redis 与 Milvus 3.0 Standalone：

```bash
# 1. 启动全套基础设施与电商业务后端（含 milvus-etcd、milvus-minio、milvus-standalone 与 redis）
docker compose -f docker-compose.infra.yml up -d --build

# 2. 分别确认电商后端、Milvus 3.0 与 Redis 健康就绪
curl --noproxy '*' -f http://127.0.0.1:8081/actuator/health
curl --noproxy '*' -f http://127.0.0.1:9091/healthz
docker compose -f docker-compose.infra.yml exec redis redis-cli ping

# 3. 启动第 41 课综合总演习 Agent 后端
cd agent-course-versions/lesson-41-final-rehearsal/backend
python main.py
```

各课在 Redis 和 Milvus 中均使用独立的键空间与集合名（本课集合名形如 `xiaozhe_lesson41_kb_2560d_<hash>`）。启动后：
- 问一句 `"618 大促满减和金卡会员券能不能叠加？"`，可在 `session_state.rag` 核对 `retrieval_mode="milvus_native_hybrid"`、`rerank_mode="commercial_reranker"`、`rerank_degraded=false` 与 `collection_name`；
- 用同一用户和会话先查一笔自己的订单，重启这节课的 Agent，在会话过期前问 `"刚才那个订单现在什么状态？"`，可在 `session_state.memory_store` 看到跨进程读取命中结果；发起未发货退款暂停等待主管审批后，即使重启 Agent 进程，调用 `POST /chat/resume` 仍能从 Redis 读回冻结事实并通过 Lua 原子幂等校验完成恢复。

如果要执行免外部依赖的 15 条确定性离线回归（无需启动 Docker 容器与在线模型），可用显式离线环境变量启动后端后调用 `/eval/run`：

```bash
AGENT_SESSION_MEMORY_BACKEND=memory AGENT_WORKFLOW_STORAGE_BACKEND=memory AGENT_COURSE_OFFLINE_RAG=1 AGENT_COURSE_OFFLINE_FACTS=1 AGENT_COURSE_DISABLE_LLM=1 python main.py
```

```bash
curl -s -X POST http://127.0.0.1:8000/eval/run \
  -H 'Content-Type: application/json' -d '{}'
```

返回里的 `passed` 应为 15，`failed` 应为 0。这里检查的是 answer、Tool、RAG citation、Trace、session_state，以及 3 条审批恢复 / resume 场景，不只是最终话术。在线全栈模式下同样可调用 `/eval/run` 观察真实模型与检索链路表现。

## 重建 Redis 后，会话还接得上吗？

第 32 课重启的是 Agent，比较的是 `session_state.memory_store.instance_id`。这一次让 Agent 一直运行，换掉 Redis 容器。要比较的是 Redis 的容器 ID，以及新容器挂回原数据卷后，能否读出旧容器写入的订单线索和待补字段。

**启动独立的实验 Redis。** 保持小哲电商公司的业务后端在 8081 端口运行。在代码仓根目录另开一个终端，macOS 或 Linux 执行 `export REDIS_PORT=16379`，Windows PowerShell 执行 `$env:REDIS_PORT = "16379"`。以下 Compose 命令都在这个终端执行。项目名 `l41-aof-lab` 让本次实验使用独立的命名卷 `l41-aof-lab_redis-data`，16379 端口可以和日常课程用的 6379 共存。

```bash
docker compose -p l41-aof-lab -f docker-compose.infra.yml up -d --wait redis
docker compose -p l41-aof-lab -f docker-compose.infra.yml ps -q redis
```

记下第二条命令输出的容器 ID。另开一个终端，激活课程的 Python 环境，进入 `agent-course-versions/lesson-41-final-rehearsal/backend/`，在 8041 端口启动实验 Agent。这里关闭模型调用，让订单查询仍然访问真实业务后端。

macOS 或 Linux：

```bash
AGENT_SESSION_MEMORY_BACKEND=redis AGENT_SESSION_REDIS_URL=redis://127.0.0.1:16379/0 AGENT_SESSION_MEMORY_TTL_SECONDS=1800 AGENT_COURSE_DISABLE_LLM=1 AGENT_COURSE_OFFLINE_FACTS=0 python -m uvicorn main:app --host 127.0.0.1 --port 8041
```

Windows PowerShell：

```powershell
$env:AGENT_SESSION_MEMORY_BACKEND = "redis"
$env:AGENT_SESSION_REDIS_URL = "redis://127.0.0.1:16379/0"
$env:AGENT_SESSION_MEMORY_TTL_SECONDS = "1800"
$env:AGENT_COURSE_DISABLE_LLM = "1"
$env:AGENT_COURSE_OFFLINE_FACTS = "0"
python -m uvicorn main:app --host 127.0.0.1 --port 8041
```

**分别写入一笔订单和一个待补任务。** 打开 `http://127.0.0.1:8041/docs`，在 `POST /chat` 的 **Try it out** 中分别发送下面两条请求。每次实验都换两个新的会话 ID，重建后分别使用各自原来的 ID。请求体只填下面三个字段。

```json
{"runtime_user_id":"U1001","session_id":"l41-order-01","user_message":"帮我看 SO20260602103000009-a1000009 物流"}
```

```json
{"runtime_user_id":"U1001","session_id":"l41-pending-01","user_message":"请帮我查一下物流"}
```

核对两次响应中的 `session_state.memory_store` 都显示 `backend=redis` 和 `commit_status=saved`。第一个会话能看到实际查单的工具，第二个会话的 `session_state.memory.pending_clarification.required_fields` 应包含 `order_id`。

**保留数据卷，重建实验容器。** 保持 Agent 运行，在原 Compose 终端执行以下命令。相同的项目名和配置会把同一个命名卷重新挂到 `/data`。配置中的 AOF 记录 Redis 的写入，`appendfsync everysec` 表示约每秒同步一次到磁盘。

```bash
docker compose -p l41-aof-lab -f docker-compose.infra.yml up -d --wait --force-recreate redis
docker compose -p l41-aof-lab -f docker-compose.infra.yml ps -q redis
```

核对 Redis 容器 ID 已变化，再向 8041 发两条追问。保留同一用户和各自的会话 ID，只替换 `user_message`。

| 会话 | 重建后的问题 | 应看到的结果 |
|---|---|---|
| `l41-order-01` | 刚才那个订单现在到哪了 | Agent 的 `instance_id` 保持相同，`read_status=hit`、`reference_used=true`。本轮 `get_order_detail` 的 `arguments` 仍有原订单号和 `fact_source=business_api`。 |
| `l41-pending-01` | SO20260602103000009-a1000009 | 同一会话进入第 2 轮，`session_state.memory_store.turn=2`。`session_state.model.route_planner.fallback_reason=pending_clarification_resolved`，查单后 `session_state.memory.pending_clarification` 为空。 |

你也可以去掉 `AGENT_COURSE_DISABLE_LLM=1`（确保 `course.env` 已配置 `AGENT_OPENAI_API_KEY`）再做一次对照，观察开启真实大模型时路由规划、指代追问与补参的完整表现；或把 `AGENT_SESSION_MEMORY_TTL_SECONDS` 临时调短为 `10`，验证等待会话过期后 Agent 会重新询问订单号。

实验结束后，在 Agent 终端按 `Ctrl+C`。在 Compose 终端运行 `docker compose -p l41-aof-lab -f docker-compose.infra.yml stop redis`，数据卷会保留。

## 代码仓说明

本目录只保留运行当前课所需的代码、场景材料和说明。请按课程正文里的场景和代码仓根目录下的 `doc/运行手册.md` 启动当前版本，并用调试后台、curl 或课程给出的业务问题观察响应结构。
