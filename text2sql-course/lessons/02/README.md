# 第 02 版代码：一关联明细，金额怎么翻倍了

同一个订单有两条商品明细，关联后订单实付金额就出现两次。你需要先建立一条独立的正确 SQL，后面才有办法判断问数结果是否正确。

## 本版定位，以及它还不能做什么

本目录的 `start/` 是 V01，`end/` 是 V02。先运行起始版观察本节问题，再读差异，最后运行完成版验证。没有新增模型与 HTTP 查询接口。本版新增的是数据探索材料。

## 核心文件树

```text
lessons/02/
  README.md
  changes.patch
  start/                       # 上一版完成代码
  end/                         # 本版完成代码
    explore.sql
```

树中列的是本课变化文件；Java 路径位于 `end/src/main/java/course/text2sql`，静态资源位于 `end/src/main/resources/static`。数据库初始化与独立 labs 在课程根目录，保留完整目录层级。

## 核心链路

```text
orders 一行一订单 → 按订单口径筛选 → SUM(paid_cents)
```

沿这条链路读代码：先找输入，再找本课新增决定，最后找输出或状态。

## 相对上一版的改动

| 文件 | 变化 |
|---|---|
| `explore.sql` | 本课新增或修改，详见 changes.patch |

完整逐行差异见 `changes.patch`。运行快照不依赖手工应用补丁；补丁用于逐行对照变化。

## 先读三个代码落点

### 1. explore.sql：支付金额查询

[打开本版源码](end/explore.sql)

先确定 status=paid 与 paid_at 的时间归属，再求和。金额单位是分，别在截图时随意写成元。

### 2. data/init.sql.gz：订单与明细

从课程根目录加载种子数据。看一单多行如何产生，不要求学员逐行读初始化脚本。

### 3. labs/02-grain：错误与正确 SQL

先展示重复的订单行，再比较两种汇总。SUM(DISTINCT 金额)也不可靠：不同订单可以有相同金额。

## 怎么运行和验证

从Text2SQL 项目根目录（`text2sql-course/`）执行：

```sh
cd lessons/02/end
docker compose up -d --wait db redis
docker compose --profile check run --rm check
docker compose up -d --build app
curl http://127.0.0.1:18323/health
```

浏览器打开 http://127.0.0.1:18323 。启动前按根 README 配置模型 Key；固定测试不会调用模型，真实提问会调用。切换 start/end 前，先在当前目录 `docker compose down`，再进入目标快照执行同样命令。恢复实验保留数据卷。

第 01–08 版即使没有应用数据库查询，也可用统一 Compose 检查入口运行；第 08 版起的数据库测试使用课程 MySQL。第 13 版起恢复测试还使用 Redis。`check` 完成只是该版本已有测试通过，观察点以本节正文为准。

## 本节完成标准

能按本节链路说明新增能力，运行测试并解释上述观察点；能指出 V02 的边界，而不是把最终版的功能提前算给这一版。故事、练习与固定错误响应见配套图文包第 02 课。固定错误响应属于教学模拟，不需要反复请求模型来等待错误发生。
