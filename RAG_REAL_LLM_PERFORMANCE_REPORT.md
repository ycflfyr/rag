# RAG V3 模型联调与性能报告

测试日期：2026-12-15。抽取式和 Mock 均通过本地 Uvicorn 的 `POST /api/ask` 实测，各 10 并发、100 次。两组轮换使用原始数据中的 q001、q008、q015 和 q022，使用 TF-IDF、阈值 0.09、Top-K 5。计时范围为 HTTP 请求发出到客户端读完响应，使用 nearest-rank 算百分位。成功需要 HTTP 调用完成、实际生成模式符合预期且至少一个引用 ID 能在召回证据中找到。

| 模式 | 发出请求 | 成功率 | P50 | P95 | P99 | Token | 外部费用 | 重试 | 超时 |
|---|---:|---:|---:|---:|---:|---|---|---:|---:|
| 抽取式 | 100 | 100% | 45.509 ms | 96.854 ms | 103.117 ms | 不适用 | USD 0 | 0 | 0 |
| Mock | 100 | 100% | 57.585 ms | 92.706 ms | 99.740 ms | 不适用 | USD 0 | 0 | 0 |
| 真实 LLM | 0 | 未测 | 未测 | 未测 | 未测 | 未测 | 未测 | 未测 | 未测 |

Mock 在 API 进程直接注入，返回检索片段及引用 ID，无第三方网络调用。真实模式检查到缺失 `LLM_API_KEY` 和 `OPENAI_API_KEY` 后退出，阻塞结果保存在 `tests/results/performance_v3_real.json`。抽取式与 Mock 的逐请求结果分别保存在 `tests/results/performance_v3_extractive.json` 和 `tests/results/performance_v3_mock.json`。

## Provider 检查

适配器调用 Chat Completions 兼容接口，请求 JSON 对象，检查 claims 及引用 ID。模型没有提供 claims 时输出统一拒答。新增计量包含 Provider 耗时、请求次数、重试、超时及响应返回的输入、输出、总 Token。耗时包括重试等待。没有上游用量时记为空值。有重试或用量不齐时，报告中的 Token 仅为已观察值，完整成本保持为空。模拟传输验证了超时与 503 的有限指数退避、400 单次退出，以及超时耗尽仍返回计数。线上故障行为待验证。

## 复现

```powershell
python scripts/run_v3_performance.py extractive
python scripts/run_v3_performance.py mock
python scripts/run_v3_performance.py real --requests 1 --concurrency 1 --out tests/results/v3_real_smoke.json
python scripts/run_v3_performance.py real --out tests/results/v3_real_load.json
```

真实测试前在启动进程的外部环境配置 `LLM_API_KEY` 或 `OPENAI_API_KEY`，以及所选服务对应的 `LLM_BASE_URL`、`LLM_MODEL`。需要成本估算时，传入所选模型当前的 `--input-rate` 和 `--output-rate`，单位为 USD/百万 Token。应先核验单次响应内容与引用，再开始正式压测。分场景覆盖真实端点的超时和可安全触发的 400；503 等待线上观察，或在受控故障注入中单独记录。
