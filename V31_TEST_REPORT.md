# V3.1 测试报告

日期：2026-12-15

## 自动化结果

- Python 后端回归：`20 passed`，包括原有 17 项和 3 项 SSE/取消测试。
- Vue TypeScript 检查：通过，`npm --prefix frontend run build` 完成 Vite 生产构建。
- 浏览器 E2E：`7 passed`，覆盖问答、证据展开、断流重试、上传、重建、检索、运行状态，以及 320/390/768/1440 px。
- HTTP SSE 验收：正常完成、显式停止、浏览器断连均通过。
- `git diff --check`：无空白错误；仅有既有换行格式提示。

## 流式测试覆盖

`tests/test_v31_streaming.py` 验证上游 `stream=true`、增量事件、结构化结果和引用 ID；验证正常完成只保存一次；验证停止后不会保存 `completed`。`scripts/check_v31_http.py` 通过真实本地 Uvicorn HTTP 连接验证断连清理和数据库状态。

## 模式区分

- Mock/本地兼容上游：已验证，结果见上述测试。
- 抽取式降级：保留原有同步路径并通过后端回归。
- 公网真实模型：未执行。进程环境没有 `LLM_API_KEY`，仓库没有 `.env`，外部调用次数为 0。

## 当前限制

Provider 使用同步 urllib 工作线程承载上游流；取消通过关闭响应连接实现，依赖上游兼容服务及时响应断开。公网模型的实际 token、费用、P50/P95/P99 和服务商错误率需要安全配置后单独测量。
