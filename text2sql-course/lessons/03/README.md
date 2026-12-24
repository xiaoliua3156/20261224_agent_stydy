# 第 03 版代码：模型说是 JSON，Java 得知道每个字段是什么

一句自然语言要进入程序，先变成可以检查的 Plan。模型返回字符串 "null" 与 JSON 的 null 不一样；代码块包装也不应该靠录课时碰运气复现。

## 本版定位，以及它还不能做什么

本目录的 `start/` 是 V02，`end/` 是 V03。先运行起始版观察本节问题，再读差异，最后运行完成版验证。仅预览支付金额按天计划；还没有目录工具、能力校验、编译或执行。

## 核心文件树

```text
lessons/03/
  README.md
  changes.patch
  start/                       # 上一版完成代码
  end/                         # 本版完成代码
    src/main/java/course/text2sql/AiConfiguration.java
    src/main/java/course/text2sql/QueryPlanner.java
    src/main/java/course/text2sql/StageController.java
    src/main/java/course/text2sql/Types.java
    src/test/java/course/text2sql/StageTest.java
```

树中列的是本课变化文件；Java 路径位于 `end/src/main/java/course/text2sql`，静态资源位于 `end/src/main/resources/static`。数据库初始化与独立 labs 在课程根目录，保留完整目录层级。

## 核心链路

```text
问题 → ChatModel → 文本响应 → BeanOutputConverter<Plan> → Plan
```

沿这条链路读代码：先找输入，再找本课新增决定，最后找输出或状态。

## 相对上一版的改动

| 文件 | 变化 |
|---|---|
| `src/main/java/course/text2sql/AiConfiguration.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/QueryPlanner.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/StageController.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/Types.java` | 本课新增或修改，详见 changes.patch |
| `src/test/java/course/text2sql/StageTest.java` | 本课新增或修改，详见 changes.patch |

完整逐行差异见 `changes.patch`。运行快照不依赖手工应用补丁；补丁用于逐行对照变化。

## 先读三个代码落点

### 1. Types.java：Plan

[打开本版源码](end/src/main/java/course/text2sql/Types.java)

用 record 给出字段名与类型。category=null 表示没有品类筛选，字符串 "null" 表示一个真实字符串，两者业务含义不同。

### 2. QueryPlanner.java：BeanOutputConverter

[打开本版源码](end/src/main/java/course/text2sql/QueryPlanner.java)

getFormat 将输出约定放入请求，convert 把响应转成 Java 对象。转换成功后仍要做业务检查，这是后面几课的任务。

### 3. StageController.java：/plan

[打开本版源码](end/src/main/java/course/text2sql/StageController.java)

入口把问题传给规划器并返回计划。本节只在这个边界看结构；固定错误响应在独立 labs/03-demo 回放。

## 对着源码看本版关键变化

下面是 `QueryPlanner.java` 的原文节选。先在完整文件中定位，再沿本节核心链路解释它的输入与输出。

```java
        var converter = new BeanOutputConverter<>(Plan.class);
        String instruction = "把明确的支付金额按天问题转换成计划。metric=paid，dimension=day，"
                + "category没有筛选时为JSON null。end_inclusive说明是否包含末日。仅生成计划，不执行。";
        var response = model.call(new Prompt(instruction + "\n" + converter.getFormat() + "\n" + question));
        return converter.convert(response.getResult().getOutput().getText());
    }
```

## 怎么运行和验证

从Text2SQL 项目根目录（`text2sql-course/`）执行：

```sh
cd lessons/03/end
docker compose up -d --wait db redis
docker compose --profile check run --rm check
docker compose up -d --build app
curl http://127.0.0.1:18323/health
```

浏览器打开 http://127.0.0.1:18323 。启动前按根 README 配置模型 Key；固定测试不会调用模型，真实提问会调用。切换 start/end 前，先在当前目录 `docker compose down`，再进入目标快照执行同样命令。恢复实验保留数据卷。

第 01–08 版即使没有应用数据库查询，也可用统一 Compose 检查入口运行；第 08 版起的数据库测试使用课程 MySQL。第 13 版起恢复测试还使用 Redis。`check` 完成只是该版本已有测试通过，观察点以本节正文为准。

## 本节完成标准

能按本节链路说明新增能力，运行测试并解释上述观察点；能指出 V03 的边界，而不是把最终版的功能提前算给这一版。故事、练习与固定错误响应见配套图文包第 03 课。固定错误响应属于教学模拟，不需要反复请求模型来等待错误发生。
