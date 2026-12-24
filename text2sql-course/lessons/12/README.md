# 第 12 版代码：旧卡片不能批准你没看过的新计划

一个标签页改了日期，另一个标签页还拿着旧卡。你把 revision 放进提交条件，并让版本检查和状态推进处在同一个最小临界区。

## 本版定位，以及它还不能做什么

本目录的 `start/` 是 V11，`end/` 是 V12。先运行起始版观察本节问题，再读差异，最后运行完成版验证。同一应用内保证检查推进不交错；本课未实现跨应用实例协调，部署范围见根 README。

## 核心文件树

```text
lessons/12/
  README.md
  changes.patch
  start/                       # 上一版完成代码
  end/                         # 本版完成代码
    src/main/java/course/text2sql/SessionController.java
    src/test/java/course/text2sql/StageTest.java
```

树中列的是本课变化文件；Java 路径位于 `end/src/main/java/course/text2sql`，静态资源位于 `end/src/main/resources/static`。数据库初始化与独立 labs 在课程根目录，保留完整目录层级。

## 核心链路

```text
读取会话 → 校验 revision 与 stage → 更新状态/版本 → 恢复 Graph
```

沿这条链路读代码：先找输入，再找本课新增决定，最后找输出或状态。

## 相对上一版的改动

| 文件 | 变化 |
|---|---|
| `src/main/java/course/text2sql/SessionController.java` | 本课新增或修改，详见 changes.patch |
| `src/test/java/course/text2sql/StageTest.java` | 本课新增或修改，详见 changes.patch |

完整逐行差异见 `changes.patch`。运行快照不依赖手工应用补丁；补丁用于逐行对照变化。

## 先读三个代码落点

### 1. SessionController.java：版本检查

[打开本版源码](end/src/main/java/course/text2sql/SessionController.java)

客户端必须提交所见卡片的 revision。不同版本立即409，不能先更新后再解释冲突。

### 2. SessionController.java：locks

[打开本版源码](end/src/main/java/course/text2sql/SessionController.java)

按会话定位有限锁对象，保证同一会话并发确认不会都通过。不是给每个方法统一加锁。

### 3. StageTest.java：旧卡断言

[打开本版源码](end/src/test/java/course/text2sql/StageTest.java)

修改后旧版本确认失败，当前版本确认成功，执行次数仍为1。读状态和次数，不能只看 HTTP200。

## 对着源码看本版关键变化

下面是 `SessionController.java` 的原文节选。先在完整文件中定位，再沿本节核心链路解释它的输入与输出。

```java
        synchronized (locks[Math.floorMod(id.hashCode(), locks.length)]) {
            Session session = workflow.get(id);
            if (session.revision != reply.revision() || !Set.of("confirm", "clarify").contains(session.stage)) {
                throw new ResponseStatusException(HttpStatus.CONFLICT);
            }
            switch (reply.action()) {
                case "confirm" -> {
```

## 怎么运行和验证

从Text2SQL 项目根目录（`text2sql-course/`）执行：

```sh
cd lessons/12/end
docker compose up -d --wait db redis
docker compose --profile check run --rm check
docker compose up -d --build app
curl http://127.0.0.1:18323/health
```

浏览器打开 http://127.0.0.1:18323 。启动前按根 README 配置模型 Key；固定测试不会调用模型，真实提问会调用。切换 start/end 前，先在当前目录 `docker compose down`，再进入目标快照执行同样命令。恢复实验保留数据卷。

第 01–08 版即使没有应用数据库查询，也可用统一 Compose 检查入口运行；第 08 版起的数据库测试使用课程 MySQL。第 13 版起恢复测试还使用 Redis。`check` 完成只是该版本已有测试通过，观察点以本节正文为准。

## 本节完成标准

能按本节链路说明新增能力，运行测试并解释上述观察点；能指出 V12 的边界，而不是把最终版的功能提前算给这一版。故事、练习与固定错误响应见配套图文包第 12 课。固定错误响应属于教学模拟，不需要反复请求模型来等待错误发生。
