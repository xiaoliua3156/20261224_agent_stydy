# 第 09 版代码：问数账号，只拿查数所需权限

即使上层错误地提交 UPDATE，数据库也应拒绝。你把只读账号、参数绑定、超时和行数上限落实在执行边界。

## 本版定位，以及它还不能做什么

本目录的 `start/` 是 V08，`end/` 是 V09。先运行起始版观察本节问题，再读差异，最后运行完成版验证。还没有 Graph 会话确认卡。本版通过显式 approved 参数演示批准边界。

## 核心文件树

```text
lessons/09/
  README.md
  changes.patch
  start/                       # 上一版完成代码
  end/                         # 本版完成代码
    src/main/java/course/text2sql/ReadOnlyQueryExecutor.java
    src/main/java/course/text2sql/StageController.java
    src/main/resources/application.properties
    src/test/java/course/text2sql/StageTest.java
```

树中列的是本课变化文件；Java 路径位于 `end/src/main/java/course/text2sql`，静态资源位于 `end/src/main/resources/static`。数据库初始化与独立 labs 在课程根目录，保留完整目录层级。

## 核心链路

```text
批准的 Plan → 编译器 → PreparedStatement → 只读账号 → 有限结果
```

沿这条链路读代码：先找输入，再找本课新增决定，最后找输出或状态。

## 相对上一版的改动

| 文件 | 变化 |
|---|---|
| `src/main/java/course/text2sql/ReadOnlyQueryExecutor.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/StageController.java` | 本课新增或修改，详见 changes.patch |
| `src/main/resources/application.properties` | 本课新增或修改，详见 changes.patch |
| `src/test/java/course/text2sql/StageTest.java` | 本课新增或修改，详见 changes.patch |

完整逐行差异见 `changes.patch`。运行快照不依赖手工应用补丁；补丁用于逐行对照变化。

## 先读三个代码落点

### 1. ReadOnlyQueryExecutor.java：execute

[打开本版源码](end/src/main/java/course/text2sql/ReadOnlyQueryExecutor.java)

连接用配置中的 course_reader。prepareStatement 接收模板，参数逐个绑定；限制超时与返回规模。

### 2. StageController.java：ConfirmedPlan

[打开本版源码](end/src/main/java/course/text2sql/StageController.java)

批准为 false 时必须在执行器调用之前失败。测试用 verifyNoInteractions 观察边界。

### 3. DatabaseLessonTest.java：权限探针

[打开本版源码](end/src/test/java/course/text2sql/DatabaseLessonTest.java)

UPDATE id=-1 不修改正常订单，但应该得到权限错误1142；零行受影响不是权限拒绝。

## 对着源码看本版关键变化

下面是 `ReadOnlyQueryExecutor.java` 的原文节选。先在完整文件中定位，再沿本节核心链路解释它的输入与输出。

```java
            try (PreparedStatement statement = connection.prepareStatement(sql.text())) {
                statement.setQueryTimeout(3);
                statement.setMaxRows(1001);
                for (int i = 0; i < sql.params().size(); i++) statement.setObject(i + 1, sql.params().get(i));
                List<List<Object>> rows = new ArrayList<>();
                try (ResultSet result = statement.executeQuery()) {
                    while (result.next()) {
                        List<Object> row = new ArrayList<>();
                        for (int i = 1; i <= result.getMetaData().getColumnCount(); i++) row.add(result.getObject(i));
```

## 怎么运行和验证

从Text2SQL 项目根目录（`text2sql-course/`）执行：

```sh
cd lessons/09/end
docker compose up -d --wait db redis
docker compose --profile check run --rm check
docker compose up -d --build app
curl http://127.0.0.1:18323/health
```

浏览器打开 http://127.0.0.1:18323 。启动前按根 README 配置模型 Key；固定测试不会调用模型，真实提问会调用。切换 start/end 前，先在当前目录 `docker compose down`，再进入目标快照执行同样命令。恢复实验保留数据卷。

第 01–08 版即使没有应用数据库查询，也可用统一 Compose 检查入口运行；第 08 版起的数据库测试使用课程 MySQL。第 13 版起恢复测试还使用 Redis。`check` 完成只是该版本已有测试通过，观察点以本节正文为准。

## 本节完成标准

能按本节链路说明新增能力，运行测试并解释上述观察点；能指出 V09 的边界，而不是把最终版的功能提前算给这一版。故事、练习与固定错误响应见配套图文包第 09 课。固定错误响应属于教学模拟，不需要反复请求模型来等待错误发生。
