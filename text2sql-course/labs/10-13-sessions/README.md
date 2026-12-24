# 第 10–13 课会话实验说明

这些课使用原课程快照中的固定测试，不修改冻结实现。规划器的返回值为教学模拟，测试不请求真实模型。第 13 课还使用真实 Redis 和 MySQL。

## 放置目录

本目录已与逐版源码放在同一个Git仓库。测试从Text2SQL 项目根目录（`text2sql-course/`）进入对应课次运行，保留data和labs；不要只复制end到其他目录。

## 运行某一课的固定测试

从课程代码包根目录进入对应版本，例如第 12 课：

```sh
cd lessons/12/end
docker compose up -d --wait db redis
docker compose --profile check run --rm check
```

运行完在同一目录执行 `docker compose down`。切换课次前先停止上一版，保留卷。课程文档中的真实 `/sessions` 演示会请求模型，固定测试则不会。

## 每课的观察点

| 课次 | 文件 | 观察顺序 |
|---|---|---|
| 10 | `end/src/test/java/course/text2sql/StageTest.java` | 创建后 confirm；执行器零调用；批准后 done；总共一次执行 |
| 11 | 同路径 StageTest | 部分计划缺日期；调用 choose；保留 dimension；状态为 chosen |
| 12 | 同路径 StageTest | reply 后版本1；版本0确认抛冲突；版本1确认成功；只执行一次 |
| 13 | `end/src/test/java/course/text2sql/WorkflowTest.java` | 按品类缺日期；补齐后 confirm；新 Workflow 读回 choice/decision；旧卡拒绝；两个并发确认仅一次成功 |

第 11 课的 `条件保留对照.json` 是用于讲解的静态教学模拟，不是测试结果。wrong_rewrite 特意丢掉分组，用来对照 choose 为什么从旧计划保留 dimension；不能将它称作真实模型失败记录。

第 12 课使用固定计划，即使回复同一句话也推进版本。它验证旧操作失效，不验证模型能否识别“九月改十月”。

## 第 13 课重建检查清单

原 WorkflowTest 中的恢复是“新建 Workflow 对象、读取真实 Redis”。完整应用容器与 Redis 容器重建按第 13 课正文另做。记录如下字段：

```text
会话 id：
重建前 stage / revision / executions：
重建前 plan / choice / messages：
重建后 stage / revision / executions：
重建后 plan / choice / messages：
确认后 stage / executions：
```

不要用新创建会话替代旧会话恢复，不在待确认恢复实验中执行 down -v。Redis 只负责保存状态，不会替使用者批准查询。
