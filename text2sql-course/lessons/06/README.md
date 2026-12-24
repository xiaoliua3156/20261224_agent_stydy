# 第 06 版代码：字段齐了，不代表这个组合能计算

模型给出净额按品类，结构完全合法，但现有数据和编译路线不提供这项能力。先把支持范围写成可检查的计划契约。

## 本版定位，以及它还不能做什么

本目录的 `start/` 是 V05，`end/` 是 V06。先运行起始版观察本节问题，再读差异，最后运行完成版验证。还未检查用户是否真的说过口径和日期。本版只检查计划能否在产品范围内计算。

## 核心文件树

```text
lessons/06/
  README.md
  changes.patch
  start/                       # 上一版完成代码
  end/                         # 本版完成代码
    src/main/java/course/text2sql/PlanContract.java
    src/main/java/course/text2sql/StageController.java
    src/test/java/course/text2sql/StageTest.java
```

树中列的是本课变化文件；Java 路径位于 `end/src/main/java/course/text2sql`，静态资源位于 `end/src/main/resources/static`。数据库初始化与独立 labs 在课程根目录，保留完整目录层级。

## 核心链路

```text
Decision → PlanContract.normalize → 支持组合和日期区间 → 规范计划
```

沿这条链路读代码：先找输入，再找本课新增决定，最后找输出或状态。

## 相对上一版的改动

| 文件 | 变化 |
|---|---|
| `src/main/java/course/text2sql/PlanContract.java` | 本课新增或修改，详见 changes.patch |
| `src/main/java/course/text2sql/StageController.java` | 本课新增或修改，详见 changes.patch |
| `src/test/java/course/text2sql/StageTest.java` | 本课新增或修改，详见 changes.patch |

完整逐行差异见 `changes.patch`。运行快照不依赖手工应用补丁；补丁用于逐行对照变化。

## 先读三个代码落点

### 1. PlanContract.java：normalize

[打开本版源码](end/src/main/java/course/text2sql/PlanContract.java)

指标与维度应按组合判断。支持 net 和支持 category，不等于支持 net+category。

### 2. PlanContract.java：日期区间

[打开本版源码](end/src/main/java/course/text2sql/PlanContract.java)

把包含末日的输入统一到左闭右开区间。九月末日加一天成为十月一日，后面 SQL 使用 < end。

### 3. StageController.java：调用边界

[打开本版源码](end/src/main/java/course/text2sql/StageController.java)

控制器在生成后规范化计划。固定响应可以绕过模型随机性，但不会绕过这里的真实校验。

## 对着源码看本版关键变化

下面是 `PlanContract.java` 的原文节选。先在完整文件中定位，再沿本节核心链路解释它的输入与输出。

```java
    public static Plan normalize(Plan plan) {
        if (plan.end_inclusive() == null) throw new IllegalArgumentException("缺少日期末日包含标记");
        LocalDate end = LocalDate.parse(plan.end());
        if (Boolean.TRUE.equals(plan.end_inclusive())) end = end.plusDays(1);
        Plan normalized = new Plan(plan.metric(), plan.start(), end.toString(), plan.dimension(), plan.category(), false);
        validate(normalized);
        return normalized;
    }
    public static void validate(Plan plan) {
        var metric = Catalog.DATA.metrics().get(plan.metric());
        if (metric == null || !metric.dimensions().contains(plan.dimension())) {
            throw new IllegalArgumentException("不支持该指标或分组");
        }
```

## 怎么运行和验证

从Text2SQL 项目根目录（`text2sql-course/`）执行：

```sh
cd lessons/06/end
docker compose up -d --wait db redis
docker compose --profile check run --rm check
docker compose up -d --build app
curl http://127.0.0.1:18323/health
```

浏览器打开 http://127.0.0.1:18323 。启动前按根 README 配置模型 Key；固定测试不会调用模型，真实提问会调用。切换 start/end 前，先在当前目录 `docker compose down`，再进入目标快照执行同样命令。恢复实验保留数据卷。

第 01–08 版即使没有应用数据库查询，也可用统一 Compose 检查入口运行；第 08 版起的数据库测试使用课程 MySQL。第 13 版起恢复测试还使用 Redis。`check` 完成只是该版本已有测试通过，观察点以本节正文为准。

## 本节完成标准

能按本节链路说明新增能力，运行测试并解释上述观察点；能指出 V06 的边界，而不是把最终版的功能提前算给这一版。故事、练习与固定错误响应见配套图文包第 06 课。固定错误响应属于教学模拟，不需要反复请求模型来等待错误发生。
