# 第 08 版代码：退款先算到订单，再和订单相遇

订单实付 100 元、两笔退款各 10 元，直接关联会把实付带出两次。你先将退款聚合到订单粒度，再相减，最后按时间汇总。

## 本版定位，以及它还不能做什么

本目录的 `start/` 是 V07，`end/` 是 V08。先运行起始版观察本节问题，再读差异，最后运行完成版验证。本版返回 SQL 和参数，还没有应用查询执行入口。不能把编译成功当成已查库。

## 核心文件树

```text
lessons/08/
  README.md
  changes.patch
  start/                       # 上一版完成代码
  end/                         # 本版完成代码
    src/main/java/course/text2sql/SemanticSqlCompiler.java
    src/main/java/course/text2sql/StageController.java
    src/test/java/course/text2sql/DatabaseLessonTest.java
    src/test/java/course/text2sql/StageTest.java
```

树中列的是本课变化文件；Java 路径位于 `end/src/main/java/course/text2sql`，静态资源位于 `end/src/main/resources/static`。数据库初始化与独立 labs 在课程根目录，保留完整目录层级。

## 核心链路

```text
规范 Plan → SemanticSqlCompiler → SQL 文本+参数 → 数据库对照测试
```

沿这条链路读代码：先找输入，再找本课新增决定，最后找输出或状态。

## 相对上一版的改动

| 文件 | 变化 |
|---|---|
| `src/main/java/course/text2sql/SemanticSqlCompiler.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/StageController.java` | 本课新增或修改，详见 changes.patch |
| `src/test/java/course/text2sql/DatabaseLessonTest.java` | 本课新增或修改，详见 changes.patch |
| `src/test/java/course/text2sql/StageTest.java` | 本课新增或修改，详见 changes.patch |

完整逐行差异见 `changes.patch`。运行快照不依赖手工应用补丁；补丁用于逐行对照变化。

## 先读三个代码落点

### 1. SemanticSqlCompiler.java 与 semantic-model.json：退款子查询

[打开本版源码](end/src/main/java/course/text2sql/SemanticSqlCompiler.java)

净额的 source 定义位于 semantic-model.json 的 metrics.net，编译器读取该定义。先按 order_id 聚合已完成退款，再关联订单。一单两次退款得到一行合计，实付只参与一次。

### 2. SemanticSqlCompiler.java：params

[打开本版源码](end/src/main/java/course/text2sql/SemanticSqlCompiler.java)

日期与品类值放入参数列表，SQL 中保留问号。表名与表达式来自程序已支持分支。

### 3. DatabaseLessonTest.java：独立参考

[打开本版源码](end/src/test/java/course/text2sql/DatabaseLessonTest.java)

真实数据库上运行对照，结果应与手写标准一致。先看小样例，再看整库结果，避免只凭 SQL 外观判断。

## 怎么运行和验证

从Text2SQL 项目根目录（`text2sql-course/`）执行：

```sh
cd lessons/08/end
docker compose up -d --wait db redis
docker compose --profile check run --rm check
docker compose up -d --build app
curl http://127.0.0.1:18323/health
```

浏览器打开 http://127.0.0.1:18323 。启动前按根 README 配置模型 Key；固定测试不会调用模型，真实提问会调用。切换 start/end 前，先在当前目录 `docker compose down`，再进入目标快照执行同样命令。恢复实验保留数据卷。

第 01–08 版即使没有应用数据库查询，也可用统一 Compose 检查入口运行；第 08 版起的数据库测试使用课程 MySQL。第 13 版起恢复测试还使用 Redis。`check` 完成只是该版本已有测试通过，观察点以本节正文为准。

## 本节完成标准

能按本节链路说明新增能力，运行测试并解释上述观察点；能指出 V08 的边界，而不是把最终版的功能提前算给这一版。故事、练习与固定错误响应见配套图文包第 08 课。固定错误响应属于教学模拟，不需要反复请求模型来等待错误发生。
