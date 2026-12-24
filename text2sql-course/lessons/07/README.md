# 第 07 版代码：填得很满，也要问用户真的说过吗

销售额被填成支付金额、库存被补成今天，看起来完整却缺少用户决定。你在统一入口核对引用、口径和日期，而不是再加一句“请勿猜测”。

## 本版定位，以及它还不能做什么

本目录的 `start/` 是 V06，`end/` 是 V07。先运行起始版观察本节问题，再读差异，最后运行完成版验证。review 是校验通过的内部标记，不调用第二个模型。本版还没有会话按钮、SQL 和执行。

## 核心文件树

```text
lessons/07/
  README.md
  changes.patch
  start/                       # 上一版完成代码
  end/                         # 本版完成代码
    src/main/java/course/text2sql/DateEvidence.java
    src/main/java/course/text2sql/MeaningEvidence.java
    src/main/java/course/text2sql/QueryRules.java
    src/main/java/course/text2sql/StageController.java
    src/test/java/course/text2sql/StageTest.java
```

树中列的是本课变化文件；Java 路径位于 `end/src/main/java/course/text2sql`，静态资源位于 `end/src/main/resources/static`。数据库初始化与独立 labs 在课程根目录，保留完整目录层级。

## 核心链路

```text
候选 Decision → QueryRules.check → 能力与目录 → 引用真实性 → 口径/日期依据 → clarify 或 review
```

沿这条链路读代码：先找输入，再找本课新增决定，最后找输出或状态。

## 相对上一版的改动

| 文件 | 变化 |
|---|---|
| `src/main/java/course/text2sql/DateEvidence.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/MeaningEvidence.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/QueryRules.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/StageController.java` | 本课新增或修改，详见 changes.patch |
| `src/test/java/course/text2sql/StageTest.java` | 本课新增或修改，详见 changes.patch |

完整逐行差异见 `changes.patch`。运行快照不依赖手工应用补丁；补丁用于逐行对照变化。

## 先读三个代码落点

### 1. QueryRules.java：hasEvidence

[打开本版源码](end/src/main/java/course/text2sql/QueryRules.java)

消息下标必须有效，quote 必须来自原话。但引用存在只是第一步，“库存余额”存在也不是日期。

### 2. MeaningEvidence.java：metric / date

[打开本版源码](end/src/main/java/course/text2sql/MeaningEvidence.java)

检查已登记歧义词和日期支持关系。与 DateEvidence 一起作为现成组件提供，课上讲输入、输出和失败分支，不逐行讲解析。

### 3. QueryRules.java：clarify

[打开本版源码](end/src/main/java/course/text2sql/QueryRules.java)

保留 old.plan 与 evidence，只更新待补字段。这样下一步用户补日期时仍能利用已理解的分组。

## 对着源码看本版关键变化

下面是 `QueryRules.java` 的原文节选。先在完整文件中定位，再沿本节核心链路解释它的输入与输出。

```java
        List<String> missing = new ArrayList<>();
        if (session.choice.metric() == null && (!hasEvidence(session, "metric") || !MeaningEvidence.metric(session))) missing.add("metric");
        if (session.choice.start() == null && (!hasEvidence(session, "date") || !MeaningEvidence.date(session))) missing.add("date");
        if (!plan.dimension().equals("none") && !hasEvidence(session, "dimension")) missing.add("dimension");
        if (plan.category() != null && !hasEvidence(session, "category")) missing.add("category");
        if (!missing.isEmpty()) clarify(session, "请补充明确依据：" + missing, missing);
        else session.stage = "review";
```

## 怎么运行和验证

从Text2SQL 项目根目录（`text2sql-course/`）执行：

```sh
cd lessons/07/end
docker compose up -d --wait db redis
docker compose --profile check run --rm check
docker compose up -d --build app
curl http://127.0.0.1:18323/health
```

浏览器打开 http://127.0.0.1:18323 。启动前按根 README 配置模型 Key；固定测试不会调用模型，真实提问会调用。切换 start/end 前，先在当前目录 `docker compose down`，再进入目标快照执行同样命令。恢复实验保留数据卷。

第 01–08 版即使没有应用数据库查询，也可用统一 Compose 检查入口运行；第 08 版起的数据库测试使用课程 MySQL。第 13 版起恢复测试还使用 Redis。`check` 完成只是该版本已有测试通过，观察点以本节正文为准。

## 六个样例怎么看

所有固定响应均标注“教学模拟”。前两个是故事主线，后两个错误响应是课内验证补充，最后两条验证正常问法能继续走。

| case | 用户问题 / 模拟点 | V06应看到 | V07应看到 |
|---|---|---|---|
| metric-guess | “2026年9月销售额按天”被填成paid | query、无待补字段 | clarify、metric |
| date-guess | “查询库存余额”，日期引用填“库存余额” | query、无待补字段 | clarify、date |
| quote-not-found | 日期引用写了用户没有说过的日期 | query、无待补字段 | clarify、date |
| date-mismatch | 原话九月，计划却填十月 | query、无待补字段 | clarify、date |
| paid-clear | 九月支付金额按天汇总 | query | query、review、无待补字段 |
| stock-clear | 十月三十一日库存余额 | query | query、review、无待补字段 |

V06的 `session.stage` 仍为默认 pending；这一版按 `decision.status` 阅读模型决策。不要把 pending 说成已批准。V07校验完成后才会设置 clarify 或 review。

六个输入放在本仓库 labs/07-demo 的五个测试方法中（两条明确问题共用一个方法）；本版 StageTest 是基础回归。V06列说明尚未接入依据检查的行为，当前独立演示调用V07真实 QueryRules。


## 本节完成标准

能按本节链路说明新增能力，运行测试并解释上述观察点；能指出 V07 的边界，而不是把最终版的功能提前算给这一版。故事、练习与固定错误响应见配套图文包第 07 课。固定错误响应属于教学模拟，不需要反复请求模型来等待错误发生。
