# 第 10 版代码：先给用户一张卡，再让流程继续

程序能查出数，不代表用户已认可口径。你把生成、校验、等待用户和执行变成明确节点，先停在人工反馈，再按批准或取消路由。

## 本版定位，以及它还不能做什么

本目录的 `start/` 是 V09，`end/` 是 V10。先运行起始版观察本节问题，再读差异，最后运行完成版验证。本版 MemorySaver 只在进程内保存；没有 revision 旧卡保护或持久化恢复。

## 核心文件树

```text
lessons/10/
  README.md
  changes.patch
  start/                       # 上一版完成代码
  end/                         # 本版完成代码
    src/main/java/course/text2sql/HumanFeedbackNode.java
    src/main/java/course/text2sql/QueryPlanner.java
    src/main/java/course/text2sql/SessionController.java
    src/main/java/course/text2sql/StageController.java
    src/main/java/course/text2sql/StateCodec.java
    src/main/java/course/text2sql/Types.java
    src/main/java/course/text2sql/Workflow.java
    src/test/java/course/text2sql/StageTest.java
```

树中列的是本课变化文件；Java 路径位于 `end/src/main/java/course/text2sql`，静态资源位于 `end/src/main/resources/static`。数据库初始化与独立 labs 在课程根目录，保留完整目录层级。

## 核心链路

```text
planner → plan_validation → human_feedback → approved → sql_execute
```

沿这条链路读代码：先找输入，再找本课新增决定，最后找输出或状态。

## 相对上一版的改动

| 文件 | 变化 |
|---|---|
| `src/main/java/course/text2sql/HumanFeedbackNode.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/QueryPlanner.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/SessionController.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/StageController.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/StateCodec.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/Types.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/Workflow.java` | 本课新增或修改，详见 changes.patch |
| `src/test/java/course/text2sql/StageTest.java` | 本课新增或修改，详见 changes.patch |

完整逐行差异见 `changes.patch`。运行快照不依赖手工应用补丁；补丁用于逐行对照变化。

## 先读三个代码落点

### 1. Workflow.java：plan_validation

[打开本版源码](end/src/main/java/course/text2sql/Workflow.java)

QueryRules 通过后将内部 review 标记转为 confirm。当前流程不再调用同模型复核；明确计划直接进入人工确认。

### 2. HumanFeedbackNode.java：中断

[打开本版源码](end/src/main/java/course/text2sql/HumanFeedbackNode.java)

confirm/clarify 是等待状态。恢复后 approved 才进入执行节点，pending 回规划，cancelled 结束。

### 3. StageTest.java：零次与一次

[打开本版源码](end/src/test/java/course/text2sql/StageTest.java)

固定规划器返回明确计划，创建后断言零执行；确认后断言一次；另看取消出口。验证的是路由，不需要真实模型。

## 对着源码看本版关键变化

下面是 `Workflow.java` 的原文节选。先在完整文件中定位，再沿本节核心链路解释它的输入与输出。

```java
                .addNode("plan_validation", node_async(state -> {
                    Session session = StateCodec.read(state);
                    QueryRules.check(session);
                    if (session.stage.equals("review")) session.stage = "confirm";
                    return StateCodec.write(session);
                }))
```

## 怎么运行和验证

从Text2SQL 项目根目录（`text2sql-course/`）执行：

```sh
cd lessons/10/end
docker compose up -d --wait db redis
docker compose --profile check run --rm check
docker compose up -d --build app
curl http://127.0.0.1:18323/health
```

浏览器打开 http://127.0.0.1:18323 。启动前按根 README 配置模型 Key；固定测试不会调用模型，真实提问会调用。切换 start/end 前，先在当前目录 `docker compose down`，再进入目标快照执行同样命令。恢复实验保留数据卷。

第 01–08 版即使没有应用数据库查询，也可用统一 Compose 检查入口运行；第 08 版起的数据库测试使用课程 MySQL。第 13 版起恢复测试还使用 Redis。`check` 完成只是该版本已有测试通过，观察点以本节正文为准。

## 本节完成标准

能按本节链路说明新增能力，运行测试并解释上述观察点；能指出 V10 的边界，而不是把最终版的功能提前算给这一版。故事、练习与固定错误响应见配套图文包第 10 课。固定错误响应属于教学模拟，不需要反复请求模型来等待错误发生。
