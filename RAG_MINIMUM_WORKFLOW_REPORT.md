# RAG 最小问答闭环报告

执行日期：2026-12-14

## 已验证流程

```text
文档目录 -> 文本解析 -> 文本切分 -> TF-IDF 向量化 -> pickle 索引
-> Top-K 检索 -> 抽取式证据回答 -> sources 引用返回
```

当前回答由 `rag_system/qa.py` 生成，是抽取式证据摘要，不是外部 LLM 调用。因此模型超时、模型重试和模型降级不属于当前已实现能力。

## 实测结果

- 3 份 Markdown 成功解析，生成 3 个片段并完成索引构建。
- `GET /api/health`：200，返回 3 文档/3 片段。
- 正常 `POST /api/ask`：200，返回 answer 和 sources。
- 空问题：HTTP 422。
- 知识库外问题“公司班车每天几点发车？”：返回拒答文本，sources 为空。
- 正常回答的 `source` 为 `employee_handbook.md`，`excerpt` 与索引片段正文一致。

## 当前限制

- 没有 LLM provider 或模型适配器。
- 没有模型调用 timeout/retry/fallback 代码，无法执行真实模型超时验收。
- 上传接口未实现空文件/大小限制/重复检测/删除/处理状态。
- 引用当前返回文件名、chunk_id、score 和 excerpt，不是可点击页码引用。

## 结论

基础本地检索问答闭环已可运行；真实 LLM RAG 闭环尚未完成。
