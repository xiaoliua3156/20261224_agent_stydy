# 全十六课的独立教学材料

配套业务代码就在本仓库的app与lessons中，本目录只保存 SQL 小样本、固定模型响应和演示测试。模型响应类案例标为教学模拟。测试不使用模型密钥，也不发送付费 API 请求。

## 从本仓库运行

本目录已归入源码仓库。以下命令从Text2SQL 项目根目录（`text2sql-course/`）执行，主源码挂载为`/course`，实验挂载为`/labs`。Maven模块仍显式使用`-Dcourse.root=/course`，不需要旁边另放一个文档包。

## 第 02 课：同一张订单的钱算了几遍

在课程代码包根目录启动数据库：

```sh
docker compose up -d --wait db
```

然后运行文档包中的两份文件：

```sh
docker compose exec -T db mysql --default-character-set=utf8mb4 -ucourse_reader -pdemo-readonly-local text2sql_course < labs/02-grain/01-订单粒度.sql
docker compose exec -T db mysql --default-character-set=utf8mb4 -ucourse_reader -pdemo-readonly-local text2sql_course < labs/02-grain/02-增加一条明细.sql
```

两份文件都只使用 CTE，没有创建或修改业务表。第一份应得到 `20000 / 30000 / 10000`，第二份应得到 `20000 / 40000 / 10000`。

数字依次是：按订单求和、关联后直接求和、按金额值去重。只增加明细时，正确总额保持不变。

## 第 03–05 课：运行独立演示测试

下面命令从**Text2SQL 项目根目录（`text2sql-course/`）**执行。Docker 提供 Java 和 Maven 环境。第一次会下载依赖。

```sh
docker run --rm \
  -v "$PWD:/course:ro" \
  -v "$PWD/labs:/labs" \
  -w /labs/03-demo \
  maven:3.9.6-eclipse-temurin-17 \
  mvn -B -Dcourse.root=/course test
```

把 `-w /labs/03-demo` 分别换成 `/labs/04-demo`、`/labs/05-demo`，即可运行对应课次。原课程源码以只读方式挂载；编译产物写进实验目录的 target，不改业务文件。

| 课次 | 打开哪个测试 | 观察什么 |
|---|---|---|
| 03 | `03-demo/src/test/java/course/text2sql/OutputDemoTest.java` | 普通解析器拒绝代码围栏，转换器处理围栏；字符串 null 与真正空值不同；固定响应通过真实规划器 |
| 04 | `04-demo/src/test/java/course/text2sql/CatalogToolDemoTest.java` | 经 ToolCallbacks 调用真实目录；固定错误/修正计划使用不同的表名和指标名 |
| 05 | `05-demo/src/test/java/course/text2sql/RegistryDemoTest.java` | 工具摘要与计算定义分工；只改内存中的描述，工具返回随之改变 |

第 04 课两份响应在 `04-demo/src/test/resources/before.json` 和 `after.json`。前者的 `daily_revenue / sales_summary` 是人为构造的错误名称，后者使用目录中的 `paid / orders`。

此处的修正由固定样例提供，不是假装模型随机运行了一次就自行纠正；课堂用它定位问题，再查看工具接入代码。完整 Agent 的真实调用入口仍然是对应快照的 `/plan`。

## 看懂输出

测试输出中的关键行对应课堂观察点：

```text
FENCE: plain JSON parser rejects; BeanOutputConverter returns paid/null
NULL: quoted value stays String; corrected JSON null becomes Java null
TOOL: 本阶段只演示paid……
FIXTURE: guessed daily_revenue/sales_summary -> catalog paid/orders
REGISTRY: summary omits expression; typed catalog retains calculation
UPDATE: in-memory description reaches tool; original registry unchanged
```

Maven 的 `Tests run`、`Failures` 和 `Errors` 是测试结果；这些英文行是方便课堂找到观察点的输出，不是模型回答。

## 第 06–08 课：把计划约束与退款算法跑一遍

沿用上面的 Maven 命令，把工作目录依次改成 `/labs/06-demo`、`/labs/07-demo`、`/labs/08-demo`。

| 课次 | 测试文件 | 观察点 |
|---|---|---|
| 06 | `ContractDemoTest.java` | 拒绝 net/category；规范化日期且不重复加一天；库存快照约束 |
| 07 | `EvidenceDemoTest.java` | 歧义口径追问；无日期、伪造引用、日期错位被拦；明确问题继续 |
| 08 | `CompilerDemoTest.java` | 参数顺序、控制器日期规范化、不支持计划拒绝 |
| 08 | `RefundDatabaseDemoTest.java` | 用真实编译器和 PreparedStatement 查临时表，预期 11000 分 |

第 06、07 课包含固定模型计划，属于教学模拟，不调用模型。第 08 课数据库测试需设置 `DEMO_JDBC_URL`；没有该环境变量时会跳过，不能把跳过当成通过。

### 第 08 课数据库验证

从同时包含两个课程目录的工作目录执行。这里创建独立教学数据库，测试只创建连接级临时表。

```sh
docker network create text2sql-demo08
docker run -d --name text2sql-demo08-db --network text2sql-demo08 --network-alias db \
  -e MYSQL_ROOT_PASSWORD=teaching-temp -e MYSQL_DATABASE=demo mysql:8.0
# 等待数据库就绪；下面命令返回 mysqld is alive 后继续
docker exec text2sql-demo08-db mysqladmin -uroot -pteaching-temp ping

docker run --rm --network text2sql-demo08 \
  -e 'DEMO_JDBC_URL=jdbc:mysql://db:3306/demo?useSSL=false&allowPublicKeyRetrieval=true' \
  -v "$PWD:/course:ro" \
  -v "$PWD/labs:/labs" -w /labs/08-demo \
  maven:3.9.6-eclipse-temurin-17 mvn -B -Dcourse.root=/course test
```

这一模块应为 5 项通过、0 跳过，其中包含原版本的一项 StageTest。数据库案例的独立期望是 `(10000-1000-2000)+4000=11000`；pending 退款不扣减，没有退款的订单仍保留，10 月订单不计入 9 月。

单订单、两笔退款的错误/修正 SQL 另放在 `08-refund/before.sql` 和 `after.sql`：

```sh
docker exec -i text2sql-demo08-db mysql -uroot -pteaching-temp demo < labs/08-refund/before.sql
docker exec -i text2sql-demo08-db mysql -uroot -pteaching-temp demo < labs/08-refund/after.sql
```

前者 17000 分，后者 7000 分。验证后清理本次容器和网络：

```sh
docker rm -fv text2sql-demo08-db
docker network rm text2sql-demo08
```

## 第 09–16 课补充材料

- [第09课权限探针](09-readonly/权限探针.sql)：以课程只读账号运行，预期 UPDATE 权限错误1142。
- [第10–13课会话实验说明](10-13-sessions/README.md)：复用原版本的 StageTest/WorkflowTest，包含不同验证层次与重建观察表。
- [第11课条件保留对照](10-13-sessions/条件保留对照.json)：静态教学模拟，比较错误重写与正确合并，不计入模型效果。
- 第14课使用 V14 网页输入确认，第15课在其上增加结果和CSV；正文已放入本轮实际截图。
- [第16课独立标准SQL](16-acceptance/独立标准.sql)：三道公开练习的独立答案定义，按同一课程数据执行后与应用比对。
- [第16课验收记录模板](16-acceptance/验收记录模板.csv)：实际结果由执行者填写，不预填通过。

