# Harbor Intake · 舟达

A mobile application flow with a local mock service. Consent, seven questions, versioned answers and a time slot in one short walkthrough.

![375 px onboarding, 390 px policy card, 414 px large text appointment](docs/mobile-result.jpg)

## 启动

在项目根目录执行以下命令，在本机打开[海报入口](http://127.0.0.1:8092/?source_channel=poster)。

```sh
docker compose up --build -d demo
docker compose --profile test run --rm --build checks
```

未同意时，“开始报名”不可用。点“暂不同意”可查看咨询入口。返回勾选后，依次点“小舟、91 年 5 月、云港街道、全职、有车、本周、一年以上”。[第 5 项页面](docs/mobile-flow.jpg)可刷新，进度从会话恢复。完成后查看“需要带什么？”，核对北港站到访说明 v2.1，再选一个面试时段。

打开“查看与管理”可查预约编号、已选项目、下载 JSON 副本或清空后重填。改约后再取消，页面回到选时段。撤回并删除后，刷新页面应回到告知页。结束演示执行 `docker compose down`。

## 可复跑的检查

- [10 项检查](tests/test_intake.py)包含真实回环 HTTP 的同意记录、令牌隔离、模型输入边界、改约和撤回。一个客户端在提交第一项后停止发请求 10 秒，随后重新连接并重放相同请求，进度仍为 1/7。
- [组合用例](tests/scenarios.py)独立列出每个选项和预期字段，笛卡尔积有 432 条不同路径，共核对 3,024 个字段。两条固定政策问答交替出现，检查文档名、版本和回答要点。另有 32 条异常输入。该矩阵测的是选项映射与规则覆盖，不能估算开放式问答的准确率。
- [对话状态](service/flow.py)只传字段标识和选项序号给本机模型替身。未知政策转人工，模拟超时后继续表单。用“2018 年 5 月”走未成年示例，终止后不得再追问。
- [API](docs/openapi.json)使用会话令牌。领取令牌要提交渠道、同意版本和时间。对话响应包含 reply、quick_replies、progress 和 actions。浏览器只在本标签页的 sessionStorage 中记录会话标识和令牌。会话有效期 15 分钟，服务器在内存中定期清理。
- 三栏截图来自浏览器中宽度为 375、390、414 CSS 像素的独立页面。最右一栏使用应用内 150% 字号。实际系统字体、语音、电话和运营商网络需在目标设备上验收。

## 本地开发

用 Node 24 在 `web` 目录执行 `npm ci --ignore-scripts` 和 `npm run build`。回到仓库根目录，用 Python 3.12 安装 `requirements.txt`。设环境变量 `HARBOR_DEMO=1`，执行 `python -m unittest discover -s tests -v`。启动示例执行 `python -m uvicorn service.main:app --host 127.0.0.1 --port 8092 --no-access-log`。

只运行在本机，使用单进程和合成选项。演示中的站点、政策、时段和人工入口均为模拟。没有真实招聘、电话或模型请求。
