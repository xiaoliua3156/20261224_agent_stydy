# 第 01 课代码：Message 输入输出｜本地模型调用

这一版代码只验证一件事：小哲电商客服 Agent 能在本地终端把一组 `messages` 交给模型，并从模型响应里取出 `assistant message`。

它不是 Web 服务，也不提供 `/chat` 接口。

## 和下一节的区别

| 课次 | 做什么 | 不做什么 |
|---|---|---|
| 第 01 课 | 在本地运行一次模型调用，理解 `system`、`user`、`assistant` message 怎么进出模型。 | 不提供接口，不接页面，不处理会话请求。 |
| 下一节 | 把已经跑通的模型调用包成 Agent 后端服务，让外部系统能通过 HTTP 调用。 | 不重新讲 message 基础。 |

## 核心文件

```text
lesson-01-model-messages/
  main.py
```

## 模块划分

- `main.py`：本课故意保持为本地脚本，只拆出 `load_course_env`、`build_messages`、`call_chat_model` 和 `extract_assistant_message` 这几个函数。
- 这一课还没有 `api/`、`agents/` 或 `models/` 包，因为目标是先看清模型消息进出；第 02 课才把它升级成可被外部调用的后端服务。

## 模型配置

这一课读取统一课程配置：

```text
agent-course-versions/course.env
```

也可以通过环境变量指定其他配置文件：

```bash
AGENT_COURSE_ENV=/path/to/course.env python main.py
```

配置示例可以参考：

```text
agent-course-versions/course.env.example
```

## 本地运行

```bash
cd agent-course-versions/lesson-01-model-messages
python main.py
```

如果没有配置有效的 `AGENT_OPENAI_API_KEY`，脚本会明确提示模型调用未完成，不会伪造一段固定回复。

## 代码仓说明

本课是纯终端脚本，尚未启动 HTTP 接口或接入调试后台。按上文命令配置好 `course.env` 并运行 `python main.py`，看到终端打印出真实模型返回的小哲电商客服回复，即完成本课验证（环境准备详见代码仓根目录下的 `doc/运行手册.md`）。
