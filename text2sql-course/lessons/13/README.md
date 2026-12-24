# 第 13 版代码：重启之后，回来的是原来的会话

待确认的会话要在服务重建后继续等待。你换成 RedisSaver，并检查计划、选项、消息与版本是否一起恢复。

## 本版定位，以及它还不能做什么

本目录的 `start/` 是 V12，`end/` 是 V13。先运行起始版观察本节问题，再读差异，最后运行完成版验证。持久化不会替用户确认。不要在恢复实验中删除 Redis 卷。

## 核心文件树

```text
lessons/13/
  README.md
  changes.patch
  start/                       # 上一版完成代码
  end/                         # 本版完成代码
    src/main/java/course/text2sql/AiConfiguration.java
    src/main/java/course/text2sql/Workflow.java
    src/test/java/course/text2sql/CourseTest.java
    src/test/java/course/text2sql/StageTest.java
    src/test/java/course/text2sql/WorkflowTest.java
```

树中列的是本课变化文件；Java 路径位于 `end/src/main/java/course/text2sql`，静态资源位于 `end/src/main/resources/static`。数据库初始化与独立 labs 在课程根目录，保留完整目录层级。

## 核心链路

```text
Session ↔ StateCodec ↔ Graph checkpoint ↔ RedisSaver；恢复后仍需批准
```

沿这条链路读代码：先找输入，再找本课新增决定，最后找输出或状态。

## 相对上一版的改动

| 文件 | 变化 |
|---|---|
| `src/main/java/course/text2sql/AiConfiguration.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/Workflow.java` | 本课新增或修改，详见 changes.patch |
| `src/test/java/course/text2sql/CourseTest.java` | 本课新增或修改，详见 changes.patch |
| `src/test/java/course/text2sql/StageTest.java` | 本课新增或修改，详见 changes.patch |
| `src/test/java/course/text2sql/WorkflowTest.java` | 本课新增或修改，详见 changes.patch |

完整逐行差异见 `changes.patch`。运行快照不依赖手工应用补丁；补丁用于逐行对照变化。

## 先读三个代码落点

### 1. AiConfiguration.java：redisClient

[打开本版源码](end/src/main/java/course/text2sql/AiConfiguration.java)

Redis 地址来自运行环境，容器通过 redis 服务名访问。默认连接参数足够讲清这个目标。

### 2. Workflow.java：SaverConfig

[打开本版源码](end/src/main/java/course/text2sql/Workflow.java)

从 MemorySaver 换到 RedisSaver，threadId 仍用同一个会话 id。先存状态，再重建应用取回。

### 3. StateCodec.java：序列化边界

[打开本版源码](end/src/main/java/course/text2sql/StateCodec.java)

节点处理类型化 Session，序列化集中在框架边界。检查 choices、messages 和 decision，不能只确认 id 还在。

## 对着源码看本版关键变化

下面是 `Workflow.java` 的原文节选。先在完整文件中定位，再沿本节核心链路解释它的输入与输出。

```java
        graph = definition.compile(CompileConfig.builder().saverConfig(SaverConfig.builder()
                .register(RedisSaver.builder().redisson(redis).build()).build()).build());
    }
```

## 怎么运行和验证

从Text2SQL 项目根目录（`text2sql-course/`）执行：

```sh
cd lessons/13/end
docker compose up -d --wait db redis
docker compose --profile check run --rm check
docker compose up -d --build app
curl http://127.0.0.1:18323/health
```

浏览器打开 http://127.0.0.1:18323 。启动前按根 README 配置模型 Key；固定测试不会调用模型，真实提问会调用。切换 start/end 前，先在当前目录 `docker compose down`，再进入目标快照执行同样命令。恢复实验保留数据卷。

第 01–08 版即使没有应用数据库查询，也可用统一 Compose 检查入口运行；第 08 版起的数据库测试使用课程 MySQL。第 13 版起恢复测试还使用 Redis。`check` 完成只是该版本已有测试通过，观察点以本节正文为准。

## 本节完成标准

能按本节链路说明新增能力，运行测试并解释上述观察点；能指出 V13 的边界，而不是把最终版的功能提前算给这一版。故事、练习与固定错误响应见配套图文包第 13 课。固定错误响应属于教学模拟，不需要反复请求模型来等待错误发生。
