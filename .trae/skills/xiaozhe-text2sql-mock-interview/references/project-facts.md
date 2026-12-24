# 参考实现与评分边界

这是出题和复盘的参考实现，不是候选人已经实现所有内容的证明。面试中不朗读本文件。源码路径相对完整课程包根；独立安装没有源码时仍可用内置题库，不声称检查过学员代码。

## 核心链路

自然语言及会话历史 → ReactAgent用read_catalog读取小型业务目录 → Decision（query/clarify/reject、Plan、表名、引用依据）→ 程序规范化和能力、表、口径、日期依据校验 → 澄清或确认卡 → 人工确认 → 语义编译器生成参数化SQL → 只读执行 → 页面结果与CSV。

- `app/src/main/java/course/text2sql/QueryPlanner.java`：Spring AI Alibaba ReactAgent、工具、显式Schema、BeanOutputConverter。不是Python LangGraph；主路线不是模型自由写SQL。
- `app/src/main/resources/semantic-model.json`：14张表的小目录，含model/relationship/metric及ambiguousTerms；五个指标paid/count/net/shipped_orders/stock_qty。目录读取不是海量Schema语义检索。
- `PlanContract.java`、`QueryRules.java`：日期归一、支持组合与证据检查；未知表/缺必要表拒绝，已知冗余表警告。表名用于校验与解释，实际SQL由注册表和Plan决定。
- `MeaningEvidence.java`、`DateEvidence.java`：原话引用存在仍需检查口径与日期含义；日期引用须可解析且与完整原话、规范化Plan区间一致。组件按教学现成能力理解，不考背诵正则。
- `SemanticSqlCompiler.java`：用受控指标、分组与表关联生成SQL；用户日期、品类参数绑定。主代码没有同模型复核节点；`review`内部状态名不等于调用第二个模型。
- `Workflow.java`、`HumanFeedbackNode.java`：StateGraph、中断等待、更新状态后恢复；等待中不查询。
- `SessionController.java`：会话id、revision、confirm/cancel/choose/reply；分段进程内锁把读取版本、判断与推进围在一起。它不是分布式锁，也未实现端到端恰好一次。
- `StateCodec.java`：集中序列化边界，RedisSaver存checkpoint。持久化的是运行状态，不是大模型永久记忆，也不替用户确认。
- `ReadOnlyQueryExecutor.java`、`data/init.sql.gz`：数据库只读账号、参数化、超时、结果上限1000。不能把`setReadOnly(true)`单独当数据库权限保障；具体授权看初始化SQL。

以上无完整路径的Java文件均在`app/src/main/java/course/text2sql/`。

## 业务口径

- 金额单位分；paid按支付日统计成功支付订单实付金额。按品类时按明细paid_cents累计，不能把订单金额在每条明细上重复相加。
- count为支付成功订单数，按订单去重。不能把支付尝试、状态事件或包裹行数当订单数。
- net按支付订单归属，实付减这些订单全部已完成退款，含跨月退款；先按订单聚合退款再关联。不是“本月支付减本月退款申请”。不支持净额按品类。
- shipped_orders按发货时间统计，按order_id去重，一个订单多包裹仍算一单。
- stock_qty用库存余额快照on_hand，不是库存流水delta_qty简单相加。仅有2026-10-31快照，必须有明确日期。
- 常规教学问题单指标、最多一个维度；支持组合看注册表，不能泛化成任意指标维度组合。数据为合成数据，销售覆盖2026年1–10月。
- 内置日期组件的相对时间基准固定2026-10-31，面试例子优先写明确年月。若讨论真实部署的“今天”，应说明需将时钟配置化，是扩展方案。

## 版本与复习入口

每课start继承上课end；完整包读`lessons/NN/README.md`、运行代码在`lessons/NN/start|end`。成果演示包只有end，不能编造start。源码最终版在`app/`，第16课业务代码复用V15。

| 故事课 | 本版重点 | 新增基础课 | 复用原基础课 |
|---|---|---|---|
| 01 | 项目目标与成品 | 34 | 01 |
| 02 | 支付金额、统计粒度与关联重复 | 35 | — |
| 03 | ChatModel、Schema与转换 | 36 | 02、07 |
| 04 | ReactAgent读取目录工具 | 37 | 09、10 |
| 05 | 统一语义注册表 | 34、37 | 10 |
| 06 | 计划能力与日期边界 | 34、36 | 07、25 |
| 07 | 歧义口径与日期依据 | 34、38 | 24 |
| 08 | 退款聚合与参数化编译 | 35、39 | — |
| 09 | 只读执行 | 39 | 10、25 |
| 10 | Graph、中断与确认 | 38 | 20、21、24 |
| 11 | 点选澄清与条件保留 | 38 | 21、24 |
| 12 | revision与旧卡失效 | 38、39 | 21、25 |
| 13 | Redis checkpoint恢复 | 38 | 23、24 |
| 14 | 网页输入、澄清与确认 | 38、39 | 21、24 |
| 15 | 结果、金额单位与CSV | 35、38、39 | 23 |
| 16 | 交付与评测 | 40 | 27 |

新增基础课34–40依次为：Text2SQL与语义层、指标口径与统计粒度、Spring AI基础、ReactAgent与工具、Graph与中断恢复、SQL安全、Text2SQL评测。原基础课全文由原课程提供，不重复打包。

## 面试时不能混淆的边界

- 本项目查询人核对口径并确认即可；这与原售后项目的主管审批是不同业务角色。不能把原版“用户确认不算HITL”的特定判分直接沿用。
- 确认卡是用户授权和纠错机会，不等于程序已证明语义正确；JSON合法、SQL能执行、编译器稳定也不等于模型理解正确。
- 能描述确认前不执行、旧卡冲突、只读权限、重启恢复的验证方法即可；不要求背测试分数，不把历史规则主导的成绩称为独立模型盲测成绩。
- 没实现公网鉴权、多租户、分布式一致性、任意SQL问数，不影响本课受限方案的说明；如谈上线，区分现有证据与新增部署条件。
- 面试案例只使用已形成修复闭环的课程内容，不引入内部残余失败编号或要求学员复现未解决的缺陷。
