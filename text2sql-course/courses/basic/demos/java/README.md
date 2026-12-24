# 第36–40课共享Java Demo

Java17、Spring Boot3.4.8、Spring AI1.1.2、Spring AI Alibaba1.1.2.2。源码独立于故事课冻结工程，所有类共享本目录pom。

| 入口 | 内容 | 依赖 |
|---|---|---|
| basic.StructuredDemo | ChatModel与BeanOutputConverter | 模型Key |
| basic.ConversionDemo | null、字符串null、代码块 | 无外部服务 |
| basic.ToolDemo | ReactAgent实际读取目录 | 模型Key |
| basic.GraphDemo | 状态与MemorySaver | 无外部服务 |
| basic.SafetyDemo | 参数化查询与1142探针 | 课程MySQL |
| basic.EvaluationDemo | 独立金标准与错误SQL | MySQL8 |

## 运行

安装Docker并启动。进入本目录，执行 `./run.sh basic.GraphDemo`。脚本在容器里编译和运行，不要求本机安装JDK。第一次需要下载依赖。

模型Demo从环境变量SILICONFLOW_API_KEY读取Key，使用硅基流动deepseek-ai/DeepSeek-V4.1-Flash。请用你自己的账号配置环境变量，不把Key写到源码、截图或提交记录。运行 `./run.sh basic.StructuredDemo` 或 `./run.sh basic.ToolDemo`，可在类名后追加一个完整问题参数。

数据库Demo先启动课程代码包的db服务：在Text2SQL 项目根目录（`text2sql-course/`）执行 `docker compose up -d db`。默认网络是xiaozhe-text2sql-course_default；如改过项目名，以实际网络为准。

```sh
export COURSE_DOCKER_NETWORK=xiaozhe-text2sql-course_default
export COURSE_JDBC_URL='jdbc:mysql://db:3306/text2sql_course?useSSL=false&allowPublicKeyRetrieval=true'
./run.sh basic.SafetyDemo
./run.sh basic.EvaluationDemo
```

只读账号course_reader及教学密码由课程初始化脚本创建。金额单位为分。SafetyDemo的无修改UPDATE探针应被权限拒绝；其他数据库错误不会被当成通过。

已有Java17和Maven时，也可运行 `mvn package dependency:build-classpath -Dmdep.outputFile=classpath.txt`，随后用 `java -cp "target/classes:$(cat classpath.txt)" basic.GraphDemo`。此时JDBC地址应使用宿主机数据库端口，不能照抄容器别名db。

ConversionDemo、GraphDemo、EvaluationDemo不调用模型。输出格式错误的演示明确使用固定响应。完整中断、确认和Redis恢复在故事课V10–V13工程运行。
