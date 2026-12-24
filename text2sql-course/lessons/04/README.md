# 第 04 版代码：表名听着像真的，先让 Agent 看目录

模型可能把 refunds 猜成 refund_records。你把业务目录包装成工具，让 Agent 先拿到实际名称和说明，再提出计划。目录提供上下文，后续程序检查仍有自己的职责。

## 本版定位，以及它还不能做什么

本目录的 `start/` 是 V03，`end/` 是 V04。先运行起始版观察本节问题，再读差异，最后运行完成版验证。目录一次返回完整说明；本版没有向量检索或自动发现数据库结构，也不会执行 SQL。

## 核心文件树

```text
lessons/04/
  README.md
  changes.patch
  start/                       # 上一版完成代码
  end/                         # 本版完成代码
    src/main/java/course/text2sql/Catalog.java
    src/main/java/course/text2sql/Json.java
    src/main/java/course/text2sql/QueryPlanner.java
    src/main/java/course/text2sql/StageController.java
    src/main/java/course/text2sql/Types.java
    src/main/resources/decision-schema.json
    src/main/resources/policy.txt
    src/test/java/course/text2sql/StageTest.java
```

树中列的是本课变化文件；Java 路径位于 `end/src/main/java/course/text2sql`，静态资源位于 `end/src/main/resources/static`。数据库初始化与独立 labs 在课程根目录，保留完整目录层级。

## 核心链路

```text
消息历史 → ReactAgent → read_catalog 工具 → Decision → 转换检查
```

沿这条链路读代码：先找输入，再找本课新增决定，最后找输出或状态。

## 相对上一版的改动

| 文件 | 变化 |
|---|---|
| `src/main/java/course/text2sql/Catalog.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/Json.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/QueryPlanner.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/StageController.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/Types.java` | 本课新增或修改，详见 changes.patch |
| `src/main/resources/decision-schema.json` | 本课新增或修改，详见 changes.patch |
| `src/main/resources/policy.txt` | 本课新增或修改，详见 changes.patch |
| `src/test/java/course/text2sql/StageTest.java` | 本课新增或修改，详见 changes.patch |

完整逐行差异见 `changes.patch`。运行快照不依赖手工应用补丁；补丁用于逐行对照变化。

## 先读三个代码落点

### 1. Catalog.java：readCatalog

[打开本版源码](end/src/main/java/course/text2sql/Catalog.java)

这是工具返回的业务事实。先看工具内容，再看注解和注册方式，避免只记住框架写法。

### 2. QueryPlanner.java：ReactAgent.builder

[打开本版源码](end/src/main/java/course/text2sql/QueryPlanner.java)

instruction、tools 与 outputSchema 分别解决行为约定、可用动作、输出结构。agent.call 的输出仍需转换。

### 3. decision-schema.json：Decision

[打开本版源码](end/src/main/resources/decision-schema.json)

status、plan、tables、evidence 是不同职责的字段。表名是候选审计信息，不直接拼接成 SQL。

## 对着源码看本版关键变化

下面是 `QueryPlanner.java` 的原文节选。先在完整文件中定位，再沿本节核心链路解释它的输入与输出。

```java
        var agent = ReactAgent.builder().name("query_planner").model(model)
                .instruction(Json.resource("policy.txt"))
                .tools(ToolCallbacks.from(Catalog.DATA))
                .outputSchema(Json.resource("decision-schema.json")).build();
        String result = agent.call(Json.write(Map.of("messages_oldest_first", session.messages))).getText();
        return parseDecision(result);
```

## 怎么运行和验证

从Text2SQL 项目根目录（`text2sql-course/`）执行：

```sh
cd lessons/04/end
docker compose up -d --wait db redis
docker compose --profile check run --rm check
docker compose up -d --build app
curl http://127.0.0.1:18323/health
```

浏览器打开 http://127.0.0.1:18323 。启动前按根 README 配置模型 Key；固定测试不会调用模型，真实提问会调用。切换 start/end 前，先在当前目录 `docker compose down`，再进入目标快照执行同样命令。恢复实验保留数据卷。

第 01–08 版即使没有应用数据库查询，也可用统一 Compose 检查入口运行；第 08 版起的数据库测试使用课程 MySQL。第 13 版起恢复测试还使用 Redis。`check` 完成只是该版本已有测试通过，观察点以本节正文为准。

## 本节完成标准

能按本节链路说明新增能力，运行测试并解释上述观察点；能指出 V04 的边界，而不是把最终版的功能提前算给这一版。故事、练习与固定错误响应见配套图文包第 04 课。固定错误响应属于教学模拟，不需要反复请求模型来等待错误发生。
