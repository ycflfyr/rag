# RAG MVP 性能测试报告

测试日期：2026-12-14
测试脚本：`scripts/run_performance_test.py`
目标：10 并发、100 次问答请求，统计错误率、P50、P95、P99 和平均时延。

## 1. 测试命令

```powershell
python scripts/run_performance_test.py --requests 100 --concurrency 10 --out tests/results/performance.json
```

脚本使用 10 个线程向 `POST /api/ask` 发送请求，问题轮换覆盖年假、P1 故障、办公设备和客户咨询。

## 2. 实测结果

| 指标 | 目标 | 实测值 | 状态 |
|---|---:|---:|---|
| 请求总数 | 100 | 100 | 完成 |
| 并发数 | 10 | 10 | 完成 |
| 成功请求 | 99% 以上 | 100/100 | 通过 |
| 错误率 | < 1% | 0% | 通过 |
| P50 | 记录 | 63.38 ms | 记录 |
| P95 | <= 2 秒纯检索 / <= 5 秒完整问答 | 80.11 ms | 通过（抽取式回答） |
| P99 | 记录 | 85.92 ms | 记录 |

原始结果文件：`tests/results/performance.json`。测试使用预热后的本地 Uvicorn 服务，100 个请求全部成功。

## 3. 结果解释

这是当前本地抽取式 RAG API 的有效 benchmark，不代表真实外部 LLM 调用延迟，因为项目尚未接入 LLM provider。

## 4. 阻塞与修复

**限制**：尚未覆盖真实 LLM 超时、重试、降级，也未记录 CPU/RSS 内存趋势。
**后续**：接入明确的 LLM adapter 后，分别测量纯检索和完整问答延迟。

## 5. 尚未执行的性能项目

- 100 MB 文档集构建吞吐（目标 >= 5 MB/分钟）
- 10 分钟持续压测
- CPU、RSS 内存和内存增长趋势
- 多轮会话及 Agent 工具执行性能
