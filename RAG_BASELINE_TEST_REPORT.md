# RAG MVP 基准测试报告

测试日期：2026-12-14  
测试目标：基于验收清单，对当前仓库的文档解析、知识库检索、引用和无答案拒答进行可重复验收。  
代码基线：本地 `main` / `7c42d80`；远端 `main` / `6854d4b`。本地工作区包含本次验收新增的未提交测试文件。

## 1. 测试环境

- Windows，Python 3.11.9：`C:\Users\华硕\AppData\Local\Programs\Python\Python311\python.exe`
- 已发现：FastAPI、Uvicorn、NumPy、pypdf、python-docx
- 缺失：`scikit-learn==1.6.1`
- 因 `rag_system/retriever.py` 在导入阶段依赖 scikit-learn，`app.py` 和 `KnowledgeBaseService` 无法启动。
- 未修改业务实现，也未使用替代检索器冒充生产检索结果。

## 2. 基准数据集

文件：`tests/data/rag_baseline.json`  
规模：50 条

- 40 条有答案问题：员工制度、信息安全、IT 支持、客户服务、同义问法和复杂组合问题。
- 10 条无答案问题：班车、餐补、股票期权、会议室等知识库外主题。
- 每条有答案问题标记预期来源文件和证据关键词。

执行命令：

```powershell
python scripts/run_baseline_eval.py --out tests/results/baseline.json
```

## 3. 已执行检查

| 检查 | 结果 | 证据 |
|---|---|---|
| Python 语法编译 | 通过 | `python -m compileall -q app.py rag_system scripts tests` |
| 示例文档读取 | 通过 | 3 个文件成功读取 |
| 文档切分 | 通过 | 3 个片段，长度 204–250 字符 |
| 非法 overlap 参数 | 通过 | `chunk_size <= overlap` 被 `ValueError` 拒绝 |
| RAG 服务导入 | 阻塞 | `ModuleNotFoundError: No module named 'sklearn'` |
| Recall@5 | 未测得 | 服务无法构建检索器 |
| MRR@5 | 未测得 | 服务无法构建检索器 |
| 引用准确率 | 未测得 | 服务无法返回 sources |
| 无答案拒答率 | 未测得 | 服务无法返回 answer |

## 4. 指标结果

| 指标 | 验收门槛 | 实测值 | 状态 |
|---|---:|---:|---|
| Recall@5 | >= 0.85 | N/A | 阻塞 |
| MRR@5 | >= 0.70 | N/A | 阻塞 |
| 引用准确率 | >= 0.95 | N/A | 阻塞 |
| 无答案拒答率 | >= 0.95 | N/A | 阻塞 |

## 5. 失败原因、影响和修复建议

**原因**：运行环境未安装 `requirements.txt` 中声明的 `scikit-learn==1.6.1`；自动安装被环境审批阻止。  
**影响**：检索器导入、索引构建、FastAPI 启动、基准评测和引用验证全部无法完成。  
**修复建议**：在项目隔离虚拟环境安装依赖，确认 `python -c "import sklearn; print(sklearn.__version__)"` 输出 `1.6.1`，再执行基准脚本。不要降低指标或用其他实现替代正式结果。

## 6. 结论

当前没有可签署的 Recall@5、MRR@5、引用准确率或无答案拒答率实测结果。文档解析和切分边界检查通过，但检索质量验收被运行时依赖阻塞。
