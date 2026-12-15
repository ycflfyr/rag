# V3.1 真实 SSE 流式问答验收

日期：2026-12-15

## 结论

本地 OpenAI 兼容上游的真实 HTTP 流式闭环已通过。服务向上游发送 `stream=true`，逐条读取 SSE 增量，并通过 FastAPI SSE 转发给 Vue。完整结构化结果到达后，仍执行引用 ID 和证据支持校验，只有校验成功才保存 `completed`。

## HTTP 证据

执行：`\.venv\Scripts\python.exe scripts/check_v31_http.py`

- 正常结束：HTTP 200；收到 `start`、多条 `delta`、`complete`。
- 用户停止：HTTP 200；收到 `start`、`delta`、`interrupted`；数据库状态为 `interrupted`。
- 浏览器断开：连接关闭后数据库状态为 `interrupted`。
- 上游 SSE 请求体包含 `stream: true`。

## 取消和竞态

每次生成使用线程事件作为取消信号；停止接口先把数据库运行状态改为 `interrupted`，生成线程检测后关闭上游响应。完成保存使用带条件的状态更新，因此停止与完成并发时最多一个状态转换成功，不能把中断回答覆盖为完整成功回答。

## 未通过/未验收

没有安全配置的外部 API Key，未执行 OpenAI 或其他公网 Provider 的真实调用。本报告的上游 HTTP 证据来自本地 OpenAI 兼容 SSE 测试服务，不代表公网模型可用性、费用或延迟。
