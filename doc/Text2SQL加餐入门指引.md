# Text2SQL 加餐入门指引

这门加餐沿用小哲电商背景，使用Java17、Spring AI与Spring AI Alibaba，逐步搭建可以追问口径、生成确认卡、确认后只读查询的问数助手。

## 1. 获取代码与打开项目

已有电商课程仓库时，在仓库根执行 `git status`，保留自己的修改后执行 `git pull --ff-only`。首次获取代码按[云效代码获取操作手册](云效代码获取操作手册.md)操作。

在 Trae 打开整个 `xiaozhe-E-commerce/`，确认能看到：

```text
.agents/skills/xiaozhe-text2sql-course-assistant/
.trae/skills/xiaozhe-text2sql-course-assistant/
text2sql-course/
  app/
  lessons/01/start/
  lessons/01/end/
  lessons/16/end/
  demos/
  data/
  compose.yaml
```

## 2. 选择本节代码

| 目的 | 相对仓库根的路径 |
|---|---|
| 查课程路线 | [text2sql-course/版本路线.md](../text2sql-course/版本路线.md) |
| 跟写第07课 | text2sql-course/lessons/07/start/ |
| 查看第07课完成版 | text2sql-course/lessons/07/end/ |
| 查看本课关键代码、运行和验证方式 | text2sql-course/lessons/07/README.md |
| 操作视频末尾的成果演示 | [text2sql-course/demos/README.md](../text2sql-course/demos/README.md) |
| 启动最终完整工程 | [text2sql-course/README.md](../text2sql-course/README.md) |
| 基础课34–40动手Demo | [text2sql-course/courses/basic/README.md](../text2sql-course/courses/basic/README.md) |

每课start承接上一课end。故事课从01编号，新增基础课从34编号。

## 3. 环境与启动

先确认Docker Desktop已运行，并使用Linux容器。已有可用环境时直接复用。Windows安装资源从课程下载区取得，按其中说明安装WSL与Docker。

容器提供Java与Maven。在仓库根进入加餐目录：

```sh
cd text2sql-course
```

复制当前目录的 `.env.example` 为 `.env`，填自己的 `SILICONFLOW_API_KEY`，然后启动最终版：

```sh
docker compose up -d --build --wait
```

打开 http://localhost:18323/，试问“2026年9月支付金额按天统计”，核对确认卡后执行查询。

跟写单课时，先读该课README，再进入对应start或end执行其命令。第01–02课无需模型Key，第03课起按版本能力配置模型。各文档中“Text2SQL项目根目录”指 `text2sql-course/`。

源码构建需要下载镜像与Maven依赖。课程资源区另有Windows x64最终成果体验镜像，下载并解压后按[成果体验说明](../text2sql-course/成果体验说明.md)使用。资源目录应指向含 `runtime-linux-amd64.tar` 的那一层。

## 4. 让导学助手协助

在Trae对话中输入：

> 使用 $xiaozhe-text2sql-course-assistant，我想跟写第07课，请找到start、说明这版已有的能力，检查Docker和端口并协助启动。

运行期间保留已有服务，需要切换课程版本时先让助手确认端口和容器归属。视频中提到的“导学Skill”对应本项目的Text2SQL导学助手。

技能说明见[导学助手使用说明](../text2sql-course/导学助手使用说明.md)。工具未自动发现时，在技能设置中导入仓库根 `.trae/skills/xiaozhe-text2sql-course-assistant/` 完整目录。

## 5. 练习和面试

按每课作业推进，最终完成[结课作业](../text2sql-course/结课作业.md)。需要练项目表达时输入：

> 使用 $xiaozhe-text2sql-mock-interview，按校招标准问3题，我学到了第08课。

参考[面试Skill说明](../text2sql-course/Text2SQL模拟面试使用说明.md)。本项目面试报告保存在 `text2sql-course/interview-reports/text2sql/`。
