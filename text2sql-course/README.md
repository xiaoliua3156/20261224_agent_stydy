# 小哲电商 Text2SQL 加餐源码

本工程位于电商课程仓库的 `text2sql-course/`。跟课命令从这个目录执行，使用 AI 导学时在 Trae 打开整个 `xiaozhe-E-commerce/` 仓库。

Java17 · Spring Boot3.4.8 · Spring AI1.1.2 · Spring AI Alibaba1.1.2.2。当前业务基线为 `course-v1.2-month-range-stable-catalog`。

## 从哪开始

| 目的 | 入口 |
|---|---|
| 跟视频逐课写代码 | [版本路线](版本路线.md)，每课 `lessons/NN/start` → `end` |
| 看代码链路与运行方式 | `lessons/NN/README.md` |
| 跑视频结尾成果演示页 | [演示配套](demos/README.md)，这里只有end |
| 从源码运行最终版 | 根目录Compose与 `app/` |
| 使用可选最终成果镜像 | [成果体验说明](成果体验说明.md)，资源另行下载 |
| 跑课堂复现材料 | [labs](labs/README.md) |
| 跑基础课独立Demo | [基础Demo目录](courses/basic/README.md) |
| 用AI带学、启动与排错 | [导学Skill](导学助手使用说明.md) |
| 练项目面试表达 | [模拟面试Skill](Text2SQL模拟面试使用说明.md) |

文档和视频在课程平台单独提供；pull本仓库即可取得完整逐版代码、练习和运行材料。教师答案、制作记录与内部实验不放进学生代码仓库。

## 从源码启动

先启动Docker Desktop，使用Linux容器；已运行不用重启。Java与Maven由容器提供。

1. 从仓库根执行 `cd text2sql-course`，复制当前目录 `.env.example` 为 `.env`，填自己的 `SILICONFLOW_API_KEY`。
2. 根目录执行 `docker compose up -d --build --wait`。
3. 打开 http://localhost:18323/，例如“2026年9月支付金额按天统计”，核对确认卡后查询。
4. `docker compose --profile check run --rm check` 运行不调用模型的课程测试。
5. `docker compose down` 停止本项目；`-v`会删除数据与会话，不作为日常停止方式。

源码构建会下载基础镜像和Maven依赖，需要网络。可选成果镜像只解决最终版体验，不能代替逐课编译。切换自己的课程版本前先定位旧实例和端口，不能停止其他项目。

## 版本与学习边界

V00到V16真实递进，每课start承接上一课end；V16复用V15业务代码。按[课程大纲](课程大纲.md)学习，完成[结课作业](结课作业.md)。不以最终版镜像冒充早期版本。

主链路：模型读取小目录并生成受控计划 → 程序校验指标、日期与能力 → 用户核对并确认 → 语义编译参数化SQL → 只读查询。支持单指标、最多一个维度，金额单位分。数据为2026年1–10月合成数据，库存仅2026-10-31快照，相对时间基准也固定于该日。

Windows10 x64已有WSL/Docker环境的最终版运行已验收；源码在线构建仍受镜像与Maven网络影响。公网认证、多租户、分布式一致性和任意Schema问数不在本课范围。默认端口只绑定本机。
