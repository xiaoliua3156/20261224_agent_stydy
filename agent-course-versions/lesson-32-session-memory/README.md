# 第 32 课代码：Session Memory

这一版给 Agent 加上短期 Session Memory。它只记录业务系统确认属于当前用户的最近订单，以及从当前用户消息中提取的最近商品、最近意图和低风险偏好（当前以颜色偏好为例）；同一个 `session_id` 如果切换了 `runtime_user_id`，旧 Memory 会失效。手机号、地址、审批令牌、系统提示词请求和用户自称不会写入记忆。第 31 课已经完成的 Workflow/HITL/Resume 继续保留，Memory 只能辅助消歧，不能覆盖 checkpoint、resume_token 和冻结字段。

## 模块划分

- `main.py`：薄入口，保留 FastAPI 启动和路由挂载。
- `api/`、`config/`、`integrations/`、`tools/`：保留接口、配置、业务后端和工具执行分层。
- `memory/session_memory.py`：本课新增短期会话记忆，集中管理可写入项、拒写项和写入决策。
- `agent-course-versions/course_runtime/session_storage.py`：逐课后端共用的存储模块，负责按课次隔离读写 Redis 会话快照。收到请求时原子分配轮次（`turn`），提交时核对可信属主（`owner`）、会话代次（`generation`）与轮次，避免先发后到的慢请求覆盖新记忆。
- `tools/planning.py`：负责订单号提取、意图分类和低风险商品推断。
- `tools/tool_runtime.py`：读取并校验订单归属，只有已验证订单才能进入最近订单记忆。
- `workflows/`、`approvals/`、`state/`、`policies/`：沿用第 31 课 HITL checkpoint、恢复令牌、冻结字段复核和幂等提交。
- `agents/customer_service_agent.py`：用 Session Memory 解析“刚才那个订单”，并在退款/退货路径继续进入受控 workflow。

## 核心链路

```text
/chat
  -> classify_intent(user_message)
  -> 提取本轮订单号，按 session_id 读取记忆并核对 runtime_user_id
  -> resolve explicit order_id or "刚才那个" from Session Memory
  -> load_owned_order(order_id, runtime_user_id)
  -> 按写入策略提交本轮记忆变更
  -> refund / return? WORKFLOW.run(...) -> checkpoint + resume_token
  -> ChatResponse(memory_update, memory_snapshot)

/chat/resume
  -> 校验 workflow_id + resume_token
  -> 复核冻结业务事实
  -> 幂等提交或阻断
```

## 当前边界

- Memory 是短期会话记忆，不是长期用户画像。
- Memory 同时受 `session_id` 和可信 `runtime_user_id` 约束，不能跨用户复用。
- 默认使用 Redis 存储结构化会话记忆。Agent 重启后仍可读取未过期的线索。显式选择 `memory` 时，记忆保存在本进程中，可用于离线测试和对照实验。
- 最近订单必须先通过订单归属校验。
- 高风险退款、退货不能因为 Memory 命中就跳过审批；本课仍返回 workflow、approval 和 `/chat/resume`。
- 当前不展开 Context Builder、上下文压缩、Prompt Injection 防护、完整 Trace、Eval 或成本治理。

## 启动后端

先激活课程的 Python 环境，从代码仓根目录运行 `python -m pip install -r requirements.txt` 更新依赖。

从代码仓根目录启动业务后端和 Redis。等 `http://127.0.0.1:8081/actuator/health` 返回 `UP`，再开始查订单。

```bash
docker compose -f docker-compose.infra.yml up -d --build mysql ecommerce-service redis
docker compose -f docker-compose.infra.yml exec redis redis-cli ping
```

第二条命令应返回 `PONG`。本地实验使用以下默认值，如需调整，在 `agent-course-versions/course.env` 中修改对应项。TTL 单位是秒，1800 秒等于 30 分钟。

```dotenv
AGENT_SESSION_MEMORY_BACKEND=redis
AGENT_SESSION_REDIS_URL=redis://127.0.0.1:6379/0
AGENT_SESSION_MEMORY_TTL_SECONDS=1800
```

在同一个已激活 Python 环境的终端启动 Agent。

```bash
cd agent-course-versions/lesson-32-session-memory/backend
python main.py
```

## 截图对照

先发送 `帮我看 SO20260602103000009-a1000009 物流`，再发送 `刚才那个订单现在到哪了？`。聊天区重点看 Agent 能把“刚才那个订单”解析回已经校验过归属的订单号：

![第 32 课 Memory 多轮追问回答](./screenshots/memory-followup-answer.png)

观察台里重点看 `Memory`：`Session Memory` 保存的是最近商品和最近订单，不是把所有聊天原文都塞进上下文：

![第 32 课 Session Memory 观察台](./screenshots/session-memory-panel.png)

## 在同一个会话里验证重启恢复

打开 `http://127.0.0.1:8000/docs`，展开 `POST /chat`，点击 **Try it out**。用下面的 JSON 替换整个请求体，点击 **Execute**。实验订单属于课程用户张三（`U1001`）。这里手工填写 `runtime_user_id` 是在模拟调用方传入登录用户，实际接入客服时要从服务端登录态取值。每次从头做实验时，把示例中的 `l32-restart-01` 换成新的会话 ID，并在三轮请求中使用同一个值。

**第一轮，查指定订单。**

```json
{
  "runtime_user_id": "U1001",
  "session_id": "l32-restart-01",
  "user_message": "帮我看 SO20260602103000009-a1000009 物流"
}
```

查看响应中的 `tool_calls[0].observation.facts`，确认 `owner_matched=true`。`memory_update` 记录哪些字段通过写入策略。要确认 Redis 确实收下了这一轮，还要看 `session_state.memory_store` 的 `backend=redis` 和 `commit_status=saved`，并在 `memory_snapshot.last_order_id` 中核对订单号。

**第二轮，同一进程接住追问。** 替换整个请求体再发送。记下 `session_state.memory_store.instance_id`，并确认 `read_status=hit` 和 `reference_used=true`。

```json
{
  "runtime_user_id": "U1001",
  "session_id": "l32-restart-01",
  "user_message": "刚才那个订单现在到哪了"
}
```

**第三轮，重启后再问一遍。** 在运行 `python main.py` 的终端按 `Ctrl+C`，在同一目录重新运行 `python main.py`。让 Redis 和电商后端继续运行。等 Agent 重新监听 8000 端口，在接口页面原样重发第二轮请求。三轮请求都只传用户、会话和本轮问题，第三轮无法从请求中取得订单号。

| 第三轮要核对的字段 | 预期结果 |
|---|---|
| `session_state.memory_store.instance_id` | 与第二轮不同，说明请求进入了新进程。 |
| `session_state.memory_store` 下的 `backend`、`read_status`、`reference_used` | 分别为 `redis`、`hit`、`true`，说明本轮使用了 Redis 中的订单线索。 |
| `tool_calls[0].action.tool_name`、`tool_calls[0].action.arguments.order_id` | 工具为 `get_order_detail`，参数仍是第一轮的订单号。 |
| `tool_calls[0].observation.facts` | `source=ecommerce_api` 且 `owner_matched=true`，说明业务后端在这一轮又确认了一次订单归属。 |

一次实际运行中，Agent 的进程号从 9680 变为 9686。第三轮仍命中 Redis，用记忆里的订单号重新调用了电商 API，并成功提交本轮记忆。你运行时进程号会不同，重点看它是否变化，以及新进程有没有再次调用订单工具。

想观察过期时，可以在 `course.env` 中暂时把 TTL 调为 10 秒，重启 Agent，用新的会话完成第一轮。停止发送请求，等 15 秒后发送第二轮。应看到读取未命中，Agent 请你补充订单号。完成后把 TTL 改回 1800 并重启 Agent。

若出现 `commit_status=unavailable`，先检查 Redis 是否已启动、地址和端口是否一致。本轮给出明确订单号时，业务查询仍可完成，但后续对话需要重新确认订单。恢复连接后，请使用响应里的 `session_state.memory_store.next_session_id` 开启新会话，再发第一轮请求。

## 代码仓说明

本目录只保留运行当前课所需的代码、场景材料和说明。请按课程正文里的场景和代码仓根目录下的 `doc/运行手册.md` 启动当前版本，并用调试后台、curl 或课程给出的业务问题观察响应结构。

## 真实大模型调用

本课默认会把已经确认过的 Tool、RAG、Workflow 或上下文事实交给真实 OpenAI 兼容模型生成最终客服话术，并在 `session_state.model_answer` 里记录 `used_model`、`model_name` 和降级原因。规则化回答只作为模型不可用、输出为空、测试隔离或安全边界触发时的降级兜底；它不是本课主路径。
