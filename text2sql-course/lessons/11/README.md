# 第 11 版代码：补日期时，把已经说过的条件留下

用户只补九月，不是在撤销“按品类”。选项回复把用户决定变成确定字段，更新日期时保留原指标、分组与品类。

## 本版定位，以及它还不能做什么

本目录的 `start/` 是 V10，`end/` 是 V11。先运行起始版观察本节问题，再读差异，最后运行完成版验证。自由回复仍会重新规划；本版尚未拒绝旧 revision，不用旧页来批准新计划。

## 核心文件树

```text
lessons/11/
  README.md
  changes.patch
  start/                       # 上一版完成代码
  end/                         # 本版完成代码
    src/main/java/course/text2sql/QueryRules.java
    src/main/java/course/text2sql/SessionController.java
    src/test/java/course/text2sql/StageTest.java
```

树中列的是本课变化文件；Java 路径位于 `end/src/main/java/course/text2sql`，静态资源位于 `end/src/main/resources/static`。数据库初始化与独立 labs 在课程根目录，保留完整目录层级。

## 核心链路

```text
clarify → choose → 合并旧 Plan → chosen → plan_validation → 再次确认
```

沿这条链路读代码：先找输入，再找本课新增决定，最后找输出或状态。

## 相对上一版的改动

| 文件 | 变化 |
|---|---|
| `src/main/java/course/text2sql/QueryRules.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/SessionController.java` | 本课新增或修改，详见 changes.patch |
| `src/test/java/course/text2sql/StageTest.java` | 本课新增或修改，详见 changes.patch |

完整逐行差异见 `changes.patch`。运行快照不依赖手工应用补丁；补丁用于逐行对照变化。

## 先读三个代码落点

### 1. QueryRules.java：choose

[打开本版源码](end/src/main/java/course/text2sql/QueryRules.java)

从 old 取未修改字段，只有选项非空时才覆盖。dimension/category 原样保留，日期以左闭右开形式提交。

### 2. SessionController.java：choose 路由

[打开本版源码](end/src/main/java/course/text2sql/SessionController.java)

选项直接传给程序，不再让模型解释按钮含义。其他口径走重新描述，不给“都不是”硬塞指标。

### 3. StageTest.java：条件保留断言

[打开本版源码](end/src/test/java/course/text2sql/StageTest.java)

测试给出 category 的部分计划，补日期后检查分组不变。静态 wrong_rewrite 仅用于解释错误模式。

## 对着源码看本版关键变化

下面是 `QueryRules.java` 的原文节选。先在完整文件中定位，再沿本节核心链路解释它的输入与输出。

```java
        Plan old = Objects.requireNonNull(session.decision.plan(), "clarification requires partial plan");
        String metric = choice.metric() == null ? old.metric() : choice.metric();
        String start = choice.start() == null ? old.start() : choice.start();
        String end = choice.end() == null ? old.end() : choice.end();
        Plan plan = new Plan(metric, start, end, old.dimension(), old.category(),
                choice.start() == null ? old.end_inclusive() : false);
        // 点选值直接进入计划，原有分组与品类原样保留。
        session.choice = new Choice(choice.metric() == null ? session.choice.metric() : choice.metric(),
```

## 怎么运行和验证

从Text2SQL 项目根目录（`text2sql-course/`）执行：

```sh
cd lessons/11/end
docker compose up -d --wait db redis
docker compose --profile check run --rm check
docker compose up -d --build app
curl http://127.0.0.1:18323/health
```

浏览器打开 http://127.0.0.1:18323 。启动前按根 README 配置模型 Key；固定测试不会调用模型，真实提问会调用。切换 start/end 前，先在当前目录 `docker compose down`，再进入目标快照执行同样命令。恢复实验保留数据卷。

第 01–08 版即使没有应用数据库查询，也可用统一 Compose 检查入口运行；第 08 版起的数据库测试使用课程 MySQL。第 13 版起恢复测试还使用 Redis。`check` 完成只是该版本已有测试通过，观察点以本节正文为准。

## 本节完成标准

能按本节链路说明新增能力，运行测试并解释上述观察点；能指出 V11 的边界，而不是把最终版的功能提前算给这一版。故事、练习与固定错误响应见配套图文包第 11 课。固定错误响应属于教学模拟，不需要反复请求模型来等待错误发生。
