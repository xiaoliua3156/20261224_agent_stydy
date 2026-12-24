# 第 14 版代码：运营不会 curl，先把输入和确认搬上网页

这一版让运营填写明确问题、补充日期、核对计划并确认。完成后显示查询已执行，下一版才展示结果与导出。

## 本版定位，以及它还不能做什么

本目录的 `start/` 是 V13，`end/` 是 V14。先运行起始版观察本节问题，再读差异，最后运行完成版验证。没有结果表或 CSV，也没有旧修复实验室页面。后端沿用 V13。

## 核心文件树

```text
lessons/14/
  README.md
  changes.patch
  start/                       # 上一版完成代码
  end/                         # 本版完成代码
    src/main/resources/static/app.js
    src/main/resources/static/index.html
    src/main/resources/static/style.css
```

树中列的是本课变化文件；Java 路径位于 `end/src/main/java/course/text2sql`，静态资源位于 `end/src/main/resources/static`。数据库初始化与独立 labs 在课程根目录，保留完整目录层级。

## 核心链路

```text
输入表单 → /sessions → 计划卡 → choose/reply/confirm → 完成提示
```

沿这条链路读代码：先找输入，再找本课新增决定，最后找输出或状态。

## 相对上一版的改动

| 文件 | 变化 |
|---|---|
| `src/main/resources/static/app.js` | 网页交互增量 |
| `src/main/resources/static/index.html` | 网页交互增量 |
| `src/main/resources/static/style.css` | 网页交互增量 |

完整逐行差异见 `changes.patch`。运行快照不依赖手工应用补丁；补丁用于逐行对照变化。

## 先读三个代码落点

### 1. static/index.html：输入与卡片

[打开本版源码](end/src/main/resources/static/index.html)

输入区、计划区、澄清区与操作区分开。确认按钮只在 confirm 显示，clarify 展示待补选项。

### 2. static/app.js：render / respond

[打开本版源码](end/src/main/resources/static/app.js)

页面读后端 stage 决定显示内容；提交带上当前 revision，409 后拉取最新会话。

### 3. static/style.css：阅读层次

[打开本版源码](end/src/main/resources/static/style.css)

突出指标口径、日期、分组与单位，让用户先核对再点确认。移动布局也应能读完卡片。

## 对着源码看本版关键变化

下面是 `app.js` 的原文节选。先在完整文件中定位，再沿本节核心链路解释它的输入与输出。

```javascript
async function respond(payload) {const snapshot=session;if(!snapshot)throw new Error('请先提问。');session=await request('/sessions/'+encodeURIComponent(snapshot.id)+'/respond',{revision:snapshot.revision,...payload});render();}
```

## 怎么运行和验证

从Text2SQL 项目根目录（`text2sql-course/`）执行：

```sh
cd lessons/14/end
docker compose up -d --wait db redis
docker compose --profile check run --rm check
docker compose up -d --build app
curl http://127.0.0.1:18323/health
```

浏览器打开 http://127.0.0.1:18323 。启动前按根 README 配置模型 Key；固定测试不会调用模型，真实提问会调用。切换 start/end 前，先在当前目录 `docker compose down`，再进入目标快照执行同样命令。恢复实验保留数据卷。

第 01–08 版即使没有应用数据库查询，也可用统一 Compose 检查入口运行；第 08 版起的数据库测试使用课程 MySQL。第 13 版起恢复测试还使用 Redis。`check` 完成只是该版本已有测试通过，观察点以本节正文为准。

## 本节完成标准

能按本节链路说明新增能力，运行测试并解释上述观察点；能指出 V14 的边界，而不是把最终版的功能提前算给这一版。故事、练习与固定错误响应见配套图文包第 14 课。固定错误响应属于教学模拟，不需要反复请求模型来等待错误发生。
