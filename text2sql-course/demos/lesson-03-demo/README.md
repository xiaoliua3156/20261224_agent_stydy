# 第03课：启动问数计划演示页

这个目录是第03课完成代码，附带演示页面和本课专用启动配置。Java业务文件与课程V03一致。当前只生成计划，不查询数据库，因此启动配置只包含app。

## 1. 准备环境

安装并启动Docker Desktop。解压本包，使用编辑器打开lesson-03-demo目录，在该目录打开终端。无需在本机安装Java或Maven，构建在Docker中完成。

若之前启动过课程其他版本，请先进入旧版本目录，执行docker compose down，释放18323端口。

## 2. 配置模型密钥

在编辑器里把.env.example复制一份，命名为.env。文件内容：

```dotenv
SILICONFLOW_API_KEY=填入你自己的硅基流动API密钥
```

本课默认使用deepseek-ai/DeepSeek-V4.1-Flash。API账号应已开通该模型并有可用额度。首次提问会产生模型调用费用。密钥仅保存在自己的.env中，不要提交到仓库。

## 3. 启动

终端必须位于包含compose.yaml、pom.xml和Dockerfile的lesson-03-demo目录：

```sh
docker compose up -d --build
```

首次需要下载Java依赖和构建镜像，等待命令正常结束。之后检查：

```sh
docker compose ps
```

app显示Up或running，端口包含127.0.0.1:18323->8080/tcp。也可以访问http://localhost:18323/health，正常应返回{"status":"ok"}。

## 4. 打开演示页

浏览器访问：

http://localhost:18323/demo.html

输入“2026年9月支付金额按天统计”，点击“生成计划”。核对支付金额paid、按天day、不限品类null；日期可能是9月1日至9月30日且包含结束日，也可能是9月1日至10月1日且不包含结束日。两者都表示九月整月。该版尚未做后续课程的日期规范化。

不要双击demo.html直接打开，页面需要同源访问已经启动的/plan接口。

## 5. 排查与停止

页面打不开：先检查Docker是否启动、是否在正确目录运行、端口是否被旧版本占用。应用刚启动时可稍等数秒再刷新。

```sh
docker compose logs --tail=80 app
```

页面能打开但提问失败：检查.env里的密钥、模型权限、额度及网络；修改.env后执行docker compose up -d --force-recreate app。

用完停止：

```sh
docker compose down
```

## 与正式课程工程的对应

src/main/java保持第03课end原样。新增页面为src/main/resources/static/demo.html；若使用原课程完整工程，只需把这个文件复制到对应目录，再按原工程的启动方式运行。第04课以后按对应版本学习，不要把第03课目录覆盖到后续版本。
