# 第 05 版代码：口径改一处，不要再追着三份提示词改

退款怎么算、库存按哪一天看，都应由业务约定集中表达。你把简单目录改成指标、模型、关系和维度的注册表，让工具统一读取。

## 本版定位，以及它还不能做什么

本目录的 `start/` 是 V04，`end/` 是 V05。先运行起始版观察本节问题，再读差异，最后运行完成版验证。注册表不会自动消除歧义；ambiguousTerms 到第 07 版才由程序强制使用。

## 核心文件树

```text
lessons/05/
  README.md
  changes.patch
  start/                       # 上一版完成代码
  end/                         # 本版完成代码
    src/main/java/course/text2sql/Catalog.java
    src/main/resources/semantic-model.json
```

树中列的是本课变化文件；Java 路径位于 `end/src/main/java/course/text2sql`，静态资源位于 `end/src/main/resources/static`。数据库初始化与独立 labs 在课程根目录，保留完整目录层级。

## 核心链路

```text
semantic-model.json → Catalog → read_catalog → ReactAgent
```

沿这条链路读代码：先找输入，再找本课新增决定，最后找输出或状态。

## 相对上一版的改动

| 文件 | 变化 |
|---|---|
| `src/main/java/course/text2sql/Catalog.java` | 本课新增或修改，详见 changes.patch |
| `src/main/resources/semantic-model.json` | 本课新增或修改，详见 changes.patch |

完整逐行差异见 `changes.patch`。运行快照不依赖手工应用补丁；补丁用于逐行对照变化。

## 先读三个代码落点

### 1. semantic-model.json：metrics

[打开本版源码](end/src/main/resources/semantic-model.json)

先读 paid 与 net 的口径差异，再看别名。别名用于对齐表达，不能把含糊的“净额”强行变成用户已经同意的口径。

### 2. semantic-model.json：models / relationships

[打开本版源码](end/src/main/resources/semantic-model.json)

关系描述帮助理解业务连接。主路线仍由后续编译器实现已支持的组合，不现场构造任意 JOIN。

### 3. Catalog.java：统一加载

[打开本版源码](end/src/main/java/course/text2sql/Catalog.java)

工具只负责把统一定义交给模型。修改定义后，先核对工具实际返回内容，而非只确认文件保存成功。

## 对着源码看本版关键变化

下面是 `Catalog.java` 的原文节选。先在完整文件中定位，再沿本节核心链路解释它的输入与输出。

```java
    public String readCatalog() {
        Map<String, Object> definitions = new LinkedHashMap<>();
        metrics.forEach((key, metric) -> definitions.put(key, Map.of("name", metric.name(),
                "aliases", metric.aliases(), "description", metric.description(),
                "dimensions", metric.dimensions(), "tables", metric.tables())));
        return Json.write(Map.of("models", models, "relationships", relationships,
```

## 怎么运行和验证

从Text2SQL 项目根目录（`text2sql-course/`）执行：

```sh
cd lessons/05/end
docker compose up -d --wait db redis
docker compose --profile check run --rm check
docker compose up -d --build app
curl http://127.0.0.1:18323/health
```

浏览器打开 http://127.0.0.1:18323 。启动前按根 README 配置模型 Key；固定测试不会调用模型，真实提问会调用。切换 start/end 前，先在当前目录 `docker compose down`，再进入目标快照执行同样命令。恢复实验保留数据卷。

第 01–08 版即使没有应用数据库查询，也可用统一 Compose 检查入口运行；第 08 版起的数据库测试使用课程 MySQL。第 13 版起恢复测试还使用 Redis。`check` 完成只是该版本已有测试通过，观察点以本节正文为准。

## 本节完成标准

能按本节链路说明新增能力，运行测试并解释上述观察点；能指出 V05 的边界，而不是把最终版的功能提前算给这一版。故事、练习与固定错误响应见配套图文包第 05 课。固定错误响应属于教学模拟，不需要反复请求模型来等待错误发生。
