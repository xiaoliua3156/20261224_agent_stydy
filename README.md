# 小哲电商项目课代码

本仓库包含电商客服 Agent 主线与 Text2SQL 加餐。用 Trae 打开整个仓库，可以发现根目录内置的课程导学与模拟面试 Skill。

| 学习项目 | 学习入口 | 代码位置 | 导学 Skill |
|---|---|---|---|
| 电商客服 Agent 主线 | [原课程入门指引](doc/小哲电商%20Agent%20项目课入门指引.md)、[运行手册](doc/运行手册.md) | [逐课代码](agent-course-versions/README.md)、ecommerce-backend、frontend | `$xiaozhe-release-course-assistant` |
| Text2SQL 加餐 | [加餐入门指引](doc/Text2SQL加餐入门指引.md)、[项目README](text2sql-course/README.md) | [版本路线](text2sql-course/版本路线.md)、text2sql-course/lessons/01–16 | `$xiaozhe-text2sql-course-assistant` |

## 电商客服 Agent 逐课启动

在仓库根目录执行当前课对应的命令。第 01–16 课可直接运行本课代码，第 46 课阅读路线图即可。

| 课次 | 启动命令 | 服务用途 |
|---|---|---|
| 16a | `docker compose -f docker-compose.infra.yml up -d milvus-standalone` | Milvus 3.0 Standalone 及其 etcd、MinIO 依赖保存共享知识索引，支持向量和中文 BM25 混合检索。 |
| 17–31 | `docker compose -f docker-compose.infra.yml up -d --build mysql ecommerce-service` | 电商后端提供订单、物流和售后数据。 |
| 32–40 | `docker compose -f docker-compose.infra.yml up -d --build mysql ecommerce-service redis` | Redis 按课次和会话保存短期线索，可在重启 Agent 后继续追问。 |
| 41–45 | `docker compose -f docker-compose.infra.yml up -d --build` | 第 41 课同时使用业务后端、Redis 会话和 Milvus 知识检索。第 42–45 课共用第 41 课后端。 |

Redis 启动后运行 `docker compose -f docker-compose.infra.yml exec redis redis-cli ping`，应返回 `PONG`。Milvus 的默认健康检查地址是 `http://127.0.0.1:9091/healthz`。模型配置和非默认端口见[运行手册](doc/运行手册.md)。

## 更新代码

如果你已经克隆了仓库，在仓库根查看 `git status`，保留自己的修改后执行：

```sh
git pull --ff-only
```

## 进入 Text2SQL 加餐

从仓库根进入加餐目录：

```sh
cd text2sql-course
```

按该目录README配置自己的模型Key，运行对应课次。完整成品使用该目录的Compose，逐课跟写使用lessons里的start/end，视频成果演示使用demos配套。

也可以直接对AI说：

> 使用 $xiaozhe-text2sql-course-assistant，找到Text2SQL第01课的起始代码，检查环境并协助我启动。

## 模拟面试

- 电商客服 Agent 主线使用 `$xiaozhe-mock-interview`。
- Text2SQL 加餐使用 `$xiaozhe-text2sql-mock-interview`，例如“按社招1–3年标准做5道主题目的模拟面试”。

课程图文、视频和环境下载资源通过课程平台提供。Text2SQL新增基础课编号34–40，复用的原基础课沿用原编号。
