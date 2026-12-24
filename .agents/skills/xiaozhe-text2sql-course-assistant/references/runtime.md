# 运行与排错

运行卡给出实际目录及argv。执行时切到该cwd，不拼接用户文本作为shell命令。`doctor --live`只调用Docker只读命令和健康端点，不安装软件、不启动/停止容器，也不调用模型。

## 初次运行和切换

1. 用inspect确认包类型、完整层级及对应的data/init.sql.gz。不要只搬走一个end目录（03独立包除外）。
2. 用lesson选择start/end或--final。start的能力是上一版，不能因为课号是13就预期它使用RedisSaver。
3. doctor检查Docker、Compose配置、所需密钥、端口和当前Compose工作目录。Docker没启动则请学员打开；未安装则根据系统提供安装指引，用户明确要求后才安装。
4. 初次启动按卡片运行`docker compose up -d --build --wait`。已经运行当前版本且健康时直接打开页面；源码改动后运行`docker compose up -d --build app`。
Compose的`--wait`不代替Spring接口就绪检查；`/health`若短时未就绪，最多等待约60秒再看日志，不反复重建容器。

5. 切换版本时，先在实际旧目录执行`docker compose down`，保留卷，再进入新目录启动。不要仅凭容器名称判断归属；doctor会检查Compose工作目录标签。若检测为其他项目，报告冲突并保留它。
6. 验收：`docker compose ps`、`/health`、本版页面。读取`docker compose logs --tail=80 app`定位问题，转述日志时隐藏密钥。

Compose配置是端口和服务名的权威。标准应用端口18323，MySQL宿主端口13323；有些演示只有app。doctor按实际config提取端口，不能为独立03包凭空增加db/redis。测试不做Windows专项验证；命令使用argv结构，技能脚本仅依赖Python标准库。

## 常见问题

| 现象 | 先看什么 | 处理 |
|---|---|---|
| Docker连接失败 | Docker Desktop是否运行 | 打开后重查；不要改业务Java |
| 18323已占用 / 看到了旧页面 | 占用容器的项目标签、工作目录、镜像 | 定位旧课或其他项目；不清所有容器 |
| Docker构建慢、拉镜像/Maven失败 | build日志和网络 | 区分依赖下载与模型错误，不随意换依赖版本 |
| 页面能打开，模型401/403 | 本课SILICONFLOW_API_KEY、账号权限 | 密钥在.env或环境变量，不发到聊天；配置后重建app |
| 模型429/503 | 额度、限流、服务可用性 | 记录错误，有界重试同一课堂例题，不改口径规则掩盖网络失败 |
| `/plan`返回404 | 是否已经到了V10以上 | V10后走`/sessions`，不是模型Key问题 |
| 找不到确认按钮/结果表 | 版本和包类型 | V03–08主要计划/编译；V09独立执行组件；V10会话；V14无结果表；V15才显示结果/CSV |
| 服务重启会话丢失 | 当前是否V13完成版及以上、Redis卷是否保留 | V10–12用内存；V13的start仍是V12，不要误判持久化坏了 |
| 旧确认返回409 | 当前revision和卡片 | 刷新当前卡，不循环提交旧卡，不跳过版本校验 |
| 库存不支持日期/分组 | 日期是否2026-10-31、维度是否none/category | 使用目录内能力，不默认今天或改成其他指标 |
| 测试显示No tests to run | 是否只是演示配套包 | 不称验收通过；完整测试使用原完整课程工程。V16演示可按README运行三题与独立SQL核对 |

如果要同时保留另一个项目，在自己的工作副本调整端口，并检查app与db所有published端口；只改Compose项目名不会解决端口冲突。端口调整仍保留127.0.0.1绑定，不把无鉴权的教学服务开放到公网。

## 端点与人工确认

早期`/plan`是text/plain；V03是Plan，V04以后是Session/Decision。V08只编译SQL，不执行；V09执行组件需要明确approved。V10起通过`POST /sessions`、`GET /sessions/{id}`及`POST /sessions/{id}/respond`处理确认、取消和补充；revision取当前响应，不写死0。点选从V11引入，旧卡强制失效从V12引入，Redis从V13引入。精确字段读取当前Types与Controller。

前端日期控件显示“包含末日”，后端规范化为排他上界，例如九月是9月1日至10月1日不含结束日。遇到含糊口径应补充/点选，不把“销售额”自行当成支付金额。
