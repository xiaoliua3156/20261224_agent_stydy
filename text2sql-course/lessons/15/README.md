# 第 15 版代码：查到了数，还要让财务拿得走

你在上一版网页上加入结果表、单位和 CSV。页面刷新恢复会话时应展示已有结果，不再次执行 SQL。

## 本版定位，以及它还不能做什么

本目录的 `start/` 是 V14，`end/` 是 V15。先运行起始版观察本节问题，再读差异，最后运行完成版验证。导出当前查询结果，不增加报表引擎、多指标看板或新的后端能力。

## 核心文件树

```text
lessons/15/
  README.md
  changes.patch
  start/                       # 上一版完成代码
  end/                         # 本版完成代码
    src/main/resources/static/app.js
    src/main/resources/static/index.html
```

树中列的是本课变化文件；Java 路径位于 `end/src/main/java/course/text2sql`，静态资源位于 `end/src/main/resources/static`。数据库初始化与独立 labs 在课程根目录，保留完整目录层级。

## 核心链路

```text
done Session → renderResults → 表格/空结果 → CSV；刷新 → GET原会话
```

沿这条链路读代码：先找输入，再找本课新增决定，最后找输出或状态。

## 相对上一版的改动

| 文件 | 变化 |
|---|---|
| `src/main/resources/static/app.js` | 网页交互增量 |
| `src/main/resources/static/index.html` | 网页交互增量 |

完整逐行差异见 `changes.patch`。运行快照不依赖手工应用补丁；补丁用于逐行对照变化。

## 先读三个代码落点

### 1. static/app.js：renderResults

[打开本版源码](end/src/main/resources/static/app.js)

按是否分组确定表头；金额用分、库存用件、订单数用单。空数组显示明确提示。

### 2. static/app.js：download

[打开本版源码](end/src/main/resources/static/app.js)

CSV 转义双引号并保留中文编码；下载触发使用现有 rows，不重新查库。

### 3. static/app.js：localStorage

[打开本版源码](end/src/main/resources/static/app.js)

保存的是会话 id。刷新拉回现有状态，次数不应增加；读失败给出重新开始入口。

## 对着源码看本版关键变化

下面是 `app.js` 的原文节选。先在完整文件中定位，再沿本节核心链路解释它的输入与输出。

```javascript
function renderResults() {
  $('result-panel').hidden=false;
  const plan=session.decision.plan, rows=session.rows||[], grouped=plan.dimension!=='none';
  $('result-unit').textContent=['paid','net'].includes(plan.metric)?'金额单位：分':plan.metric==='stock_qty'?'数量单位：件':'数量单位：单';
  const host=$('results');host.replaceChildren();
  if(!rows.length){const p=document.createElement('p');p.textContent='这个时间范围内没有记录。';host.append(p);return;}
  const table=document.createElement('table'),head=document.createElement('thead'),tr=document.createElement('tr');
  for(const text of grouped?[dimensions[plan.dimension],'数值']:['数值']){const th=document.createElement('th');th.scope='col';th.textContent=text;tr.append(th);}head.append(tr);table.append(head);
```

## 怎么运行和验证

从Text2SQL 项目根目录（`text2sql-course/`）执行：

```sh
cd lessons/15/end
docker compose up -d --wait db redis
docker compose --profile check run --rm check
docker compose up -d --build app
curl http://127.0.0.1:18323/health
```

浏览器打开 http://127.0.0.1:18323 。启动前按根 README 配置模型 Key；固定测试不会调用模型，真实提问会调用。切换 start/end 前，先在当前目录 `docker compose down`，再进入目标快照执行同样命令。恢复实验保留数据卷。

第 01–08 版即使没有应用数据库查询，也可用统一 Compose 检查入口运行；第 08 版起的数据库测试使用课程 MySQL。第 13 版起恢复测试还使用 Redis。`check` 完成只是该版本已有测试通过，观察点以本节正文为准。

## 本节完成标准

能按本节链路说明新增能力，运行测试并解释上述观察点；能指出 V15 的边界，而不是把最终版的功能提前算给这一版。故事、练习与固定错误响应见配套图文包第 15 课。固定错误响应属于教学模拟，不需要反复请求模型来等待错误发生。
